import cv2
import numpy as np
import sounddevice as sd
import wave
import threading
import subprocess
import time
import os
import queue
import asyncio
import logging as log
from typing import Optional, Any, Dict
from telethon.sync import TelegramClient

class MotionAudioRecorder:
    """
    Запись видео и аудио при движении с EMA и двумя потоками:
    - Поток записи: видеопоток, аудиопоток, EMA-детекция движения, snapshot
    - Поток обработки: конвертация и отправка через Telethon
    - Динамическая остановка: EMA < threshold и timeout
    - Фиксация настроек камеры: brightness, contrast, saturation, exposure
    - Режим отладки: отображение окна с картинкой и EMA/score
    """
    def __init__(
        self,
        *,
        video_device: int,
        audio_device: Optional[int],
        api_id: int,
        api_hash: str,
        bot_token: str,
        username: str,
        sensitivity: int = 700000,
        timeout: int = 5,
        output_dir: str = './records',
        ema_alpha: float = 0.8,
        debug: bool = False,
    ):
        # Видео/аудио параметры
        self.video_device = video_device
        self.audio_device = audio_device
        self.sensitivity = sensitivity
        self.timeout = timeout
        self.output_dir = output_dir
        self.ema_alpha = ema_alpha
        self.debug = debug
        os.makedirs(self.output_dir, exist_ok=True)

        # Telegram параметры
        self.api_id = api_id
        self.api_hash = api_hash
        self.bot_token = bot_token
        self.username = username

        # Детекция видео/аудио и фиксация камеры
        self._detect_video_props()
        self._detect_audio_props()

        # Очередь задач и событие остановки
        self.tasks = queue.Queue()
        self.stop_event = threading.Event()

        # EMA для motion score
        self.ema_score = 0.0

        log.info(
            f"Recorder initialized: device={self.video_device}, fps={self.fps:.2f}, "
            f"samplerate={self.samplerate}, ema_alpha={self.ema_alpha}; "
            f"fps={self.fps}, resolution={self.width}x{self.height}, brightness={self.brightness}, "
            f"contrast={self.contrast}, saturation={self.saturation}, exposure={self.exposure}"
        )

    def _detect_video_props(self) -> None:
        cap = cv2.VideoCapture(self.video_device)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video device {self.video_device}")
        # Основные характеристики
        self.fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        self.width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        # Фиксация текущих настроек камеры
        self.brightness = cap.get(cv2.CAP_PROP_BRIGHTNESS)
        self.contrast = cap.get(cv2.CAP_PROP_CONTRAST)
        self.saturation = cap.get(cv2.CAP_PROP_SATURATION)
        self.exposure = cap.get(cv2.CAP_PROP_EXPOSURE)
        cap.release()

    def _detect_audio_props(self) -> None:
        dev = sd.query_devices(self.audio_device, kind='input')
        self.samplerate = int(dev['default_samplerate'])
        self.channels = dev['max_input_channels']

    def _audio_worker(self, wav_path: str, stop_flag: threading.Event) -> None:
        wf = wave.open(wav_path, 'wb')
        wf.setnchannels(self.channels)
        wf.setsampwidth(2)
        wf.setframerate(self.samplerate)

        def callback(
            indata: np.ndarray,
            frames: int,
            time_info: Any,
            status: sd.CallbackFlags,
        ) -> None:
            if stop_flag.is_set():
                raise sd.CallbackStop
            data = (indata * 32767).astype(np.int16)
            wf.writeframes(data.tobytes())

        with sd.InputStream(
            device=self.audio_device,
            channels=self.channels,
            samplerate=self.samplerate,
            dtype='float32',
            callback=callback
        ):
            stop_flag.wait()
        wf.close()

    def _process_loop(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        with TelegramClient('bot', self.api_id, self.api_hash, loop=loop) as client:
            client.start(bot_token=self.bot_token)
            entity = client.get_entity(self.username)
            log.info(f"Telegram bot initialized, messages to @{self.username}")

            while not self.stop_event.is_set() or not self.tasks.empty():
                try:
                    task = self.tasks.get(timeout=1)
                except queue.Empty:
                    continue

                if task['type'] == 'snapshot':
                    path = os.path.join(self.output_dir, f"{task['base']}_snapshot.jpg")
                    cv2.imwrite(path, task['frame'])
                    log.info(f"Snapshot saved: {path}")
                    client.send_file(entity, path, caption='🔴 Motion detected')

                elif task['type'] == 'video':
                    base, frames = task['base'], task['frames']
                    avi = os.path.join(self.output_dir, f"{base}.avi")
                    wav = os.path.join(self.output_dir, f"{base}.wav")
                    mp4 = os.path.join(self.output_dir, f"{base}.mp4")
                    wf = wave.open(wav, 'rb')
                    dur = wf.getnframes() / wf.getframerate()
                    wf.close()
                    stretch = dur / (frames / self.fps) if frames and self.fps else 1.0
                    cmd = [
                        'ffmpeg', '-y',
                        '-i', avi,
                        '-i', wav,
                        '-filter:v', f"setpts={stretch}*PTS",
                        '-c:v', 'libx264',
                        '-c:a', 'aac',
                        mp4
                    ]
                    with open(os.path.join(self.output_dir, 'ffmpeg.log'), 'a') as ff_log:
                        subprocess.run(cmd, stdout=ff_log, stderr=ff_log, check=True)
                    log.info(f"MP4 created: {mp4}")
                    client.send_file(entity, mp4, caption=f"🎥 Recording saved: {base}.mp4")
                    os.remove(avi)
                    os.remove(wav)
                    log.info(f"Recording sent: {mp4}")

                self.tasks.task_done()

    def run(self) -> None:
        threading.Thread(target=self._process_loop, daemon=True).start()
        cap = cv2.VideoCapture(self.video_device)
        # Первый кадр прочитать до выставления настроек, иначе крашнется
        cap.read()

        # Фиксируем настройки камеры
        cap.set(cv2.CAP_PROP_BRIGHTNESS, self.brightness)
        cap.set(cv2.CAP_PROP_CONTRAST, self.contrast)
        cap.set(cv2.CAP_PROP_SATURATION, self.saturation)
        cap.set(cv2.CAP_PROP_EXPOSURE, self.exposure)

        stop_audio = threading.Event()
        audio_thread = None

        ret, prev = cap.read()
        attempts = 0
        while not ret and attempts < 10:
            time.sleep(0.1)
            ret, prev = cap.read()
            attempts += 1
        if not ret:
            cap.release()
            raise RuntimeError("Failed to read initial frame from video device")
        prev_gray = cv2.cvtColor(prev, cv2.COLOR_BGR2GRAY)
        self.ema_score = 0.0
        last_motion = 0.0
        recording = False
        frame_count = 0

        if self.debug:
            cv2.namedWindow("debug", cv2.WINDOW_NORMAL)
            cv2.resizeWindow("debug", self.width, self.height)
        else:
            log.info("Ready!")

        while True:
            ret, frame = cap.read()
            if not ret:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            diff = cv2.absdiff(prev_gray, gray).astype(np.int64)
            score = diff.sum()

            # Обновляем EMA
            self.ema_score = self.ema_alpha * self.ema_score + (1 - self.ema_alpha) * score
            now = time.time()


            if score > self.sensitivity:
                last_motion = now

            # Движение
            if self.ema_score > self.sensitivity:
                if not recording:
                    base = time.strftime('record_%Y%m%d_%H%M%S')
                    recording = True
                    frame_count = 0
                    wav_path = os.path.join(self.output_dir, f"{base}.wav")
                    stop_audio.clear()
                    audio_thread = threading.Thread(
                        target=self._audio_worker,
                        args=(wav_path, stop_audio)
                    )
                    audio_thread.start()
                    fourcc = cv2.VideoWriter_fourcc(*'XVID')
                    writer = cv2.VideoWriter(
                        os.path.join(self.output_dir, f"{base}.avi"),
                        fourcc,
                        self.fps,
                        (self.width, self.height)
                    )
                    log.info(
                        f"Recording started: {base}; "
                        f"Score={score} EMA={self.ema_score:.1f} Threshold={self.sensitivity}"
                    )
                    self.tasks.put({'type': 'snapshot', 'base': base, 'frame': frame.copy()})

            # Остановка: EMA < threshold и timeout
            if recording and self.ema_score < self.sensitivity and now - last_motion > self.timeout:
                recording = False
                writer.release()
                stop_audio.set()
                audio_thread.join()
                self.tasks.put({'type': 'video', 'base': base, 'frames': frame_count})

            if recording:
                writer.write(frame)
                frame_count += 1

            if self.debug:
                cv2.setWindowTitle("debug", f"score: {int(score):07d}\tema: {int(self.ema_score):07d}")
                cv2.imshow("debug", frame)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break

            prev_gray = gray

        cap.release()
        if self.debug:
            cv2.destroyAllWindows()
        self.stop_event.set()

