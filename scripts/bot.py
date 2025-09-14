import cv2
import logging as log

# Функция-заглушка для обработки изменений ползунков
def nothing(x):
    pass

# Инициализация камеры (0 — первая подключенная)
cap = cv2.VideoCapture(1)
if not cap.isOpened():
    log.error("Ошибка: не удалось открыть веб-камеру")
    exit(1)

# Получаем сырые значения параметров камеры
raw_brightness = cap.get(cv2.CAP_PROP_BRIGHTNESS)
raw_contrast   = cap.get(cv2.CAP_PROP_CONTRAST)
raw_saturation = cap.get(cv2.CAP_PROP_SATURATION)
raw_exposure   = cap.get(cv2.CAP_PROP_EXPOSURE)
log.info(f"Raw camera settings: brightness={raw_brightness}, contrast={raw_contrast}, saturation={raw_saturation}, exposure={raw_exposure}")

# Задаем диапазоны параметров
BR_MIN, BR_MAX = 0, 255
CT_MIN, CT_MAX = 0, 255
ST_MIN, ST_MAX = 0, 255
# Диапазон экспозиции от -10 до 10
EXP_MIN, EXP_MAX = -10.0, 10.0
EXP_SLIDER_MAX = 100

# Функция ограничения значения в диапазоне и приведения к int
def clamp(val, mn, mx):
    return int(max(mn, min(mx, val)))

# Вычисляем начальные положения ползунков
init_brightness = clamp(raw_brightness, BR_MIN, BR_MAX)
init_contrast   = clamp(raw_contrast,   CT_MIN, CT_MAX)
init_saturation = clamp(raw_saturation, ST_MIN, ST_MAX)

# Для экспозиции переводим значение в шкалу 0–EXP_SLIDER_MAX
init_exp_slider = int((raw_exposure - EXP_MIN) / (EXP_MAX - EXP_MIN) * EXP_SLIDER_MAX)
init_exp_slider = clamp(init_exp_slider, 0, EXP_SLIDER_MAX)

# Создаем окно и ползунки с новыми пределами
cv2.namedWindow('Webcam')
cv2.createTrackbar('Brightness', 'Webcam', init_brightness, BR_MAX, nothing)
cv2.createTrackbar('Contrast',   'Webcam', init_contrast,   CT_MAX, nothing)
cv2.createTrackbar('Saturation', 'Webcam', init_saturation, ST_MAX, nothing)
cv2.createTrackbar('Exposure',   'Webcam', init_exp_slider, EXP_SLIDER_MAX, nothing)

while True:
    ret, frame = cap.read()
    if not ret:
        log.warning("Не удалось получить кадр")
        break

    # Считываем позиции ползунков
    brightness = cv2.getTrackbarPos('Brightness', 'Webcam')
    contrast   = cv2.getTrackbarPos('Contrast',   'Webcam')
    saturation = cv2.getTrackbarPos('Saturation', 'Webcam')
    exp_slider = cv2.getTrackbarPos('Exposure',   'Webcam')

    # Применяем настройки к устройству
    cap.set(cv2.CAP_PROP_BRIGHTNESS, brightness)
    cap.set(cv2.CAP_PROP_CONTRAST,   contrast)
    cap.set(cv2.CAP_PROP_SATURATION, saturation)

    # Вычисляем реальное значение экспозиции из положения ползунка
    actual_exposure = EXP_MIN + (exp_slider / EXP_SLIDER_MAX) * (EXP_MAX - EXP_MIN)
    cap.set(cv2.CAP_PROP_EXPOSURE, actual_exposure)

    # Показ кадра
    cv2.imshow('Webcam', frame)
    if cv2.waitKey(1) & 0xFF == 27:  # ESC
        break

# Очистка ресурсов
cap.release()
cv2.destroyAllWindows()
