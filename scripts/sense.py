import cv2
import numpy as np
import time
import argparse
import logging as log

def estimate_sensitivity(video_device: int,
                         duration: float,
                         k: float,
                         normalize: bool):
    """
    Захватывает кадры с камеры в течение `duration` секунд,
    вычисляет motion_score = sum(absdiff) между соседними кадрами,
    при этом в окне выводится текущий видеопоток с заголовком,
    показывающим оставшееся время.
    Возвращает порог sensitivity = mu + k * sigma.
    Если normalize=True, score делится на число пикселей.
    """
    cap = cv2.VideoCapture(video_device)
    if not cap.isOpened():
        raise RuntimeError(f"Не удалось открыть видео-устройство #{video_device}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 20.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    num_pixels = w * h

    window_name = "Background Noise Capture"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window_name, 640, 480)

    # Считываем первый кадр
    ret, prev = cap.read()
    if not ret:
        cap.release()
        raise RuntimeError("Не удалось прочитать первый кадр для оценки")
    prev_gray = cv2.cvtColor(prev, cv2.COLOR_BGR2GRAY)

    scores = []
    start_time = time.time()

    while True:
        elapsed = time.time() - start_time
        remaining = max(0.0, duration - elapsed)
        # Обновляем заголовок окна
        title = f"{window_name} — осталось {remaining:.1f} с"
        # OpenCV >= 4.5.1:
        try:
            cv2.setWindowTitle(window_name, title)
        except AttributeError:
            # старые версии OpenCV не поддерживают setWindowTitle
            pass

        if elapsed >= duration:
            break

        ret, frame = cap.read()
        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        diff = cv2.absdiff(prev_gray, gray)
        score = float(diff.sum())
        if normalize:
            score /= num_pixels
        scores.append(score)
        prev_gray = gray

        # Показываем видео
        cv2.imshow(window_name, frame)
        # Выход по Esc
        if cv2.waitKey(int(1000/fps)) == 27:
            break

    cap.release()
    cv2.destroyAllWindows()

    if not scores:
        raise RuntimeError("Не собрано ни одного измерения")

    arr = np.array(scores)
    mu = arr.mean()
    sigma = arr.std()
    sensitivity = mu + k * sigma

    log.info(f"Оценка по {len(scores)} кадрам ({duration:.1f}s):")
    log.info(f"  среднее μ = {mu:.3f}")
    log.info(f"  σ = {sigma:.3f}")
    log.info(f"  рекомендованный sensitivity = μ + {k}·σ = {sensitivity:.3f}")
    return sensitivity

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Оценка параметра sensitivity для детектора движения"
    )
    parser.add_argument("-d", "--device", type=int, default=1,
                        help="индекс видеоустройства (default=0)")
    parser.add_argument("--duration", type=float, default=60.0,
                        help="время сбора фоновых кадров в секундах (default=60)")
    parser.add_argument("-k", type=float, default=3.0,
                        help="множитель σ (default=3.0)")
    parser.add_argument("--normalize", action="store_true",
                        help="нормировать score на число пикселей")
    args = parser.parse_args()

    estimate_sensitivity(
        video_device=args.device,
        duration=args.duration,
        k=args.k,
        normalize=args.normalize
    )
