from medstory.windows_ocr import windows as read_lines


def windows(image, language):
    raw, rows = read_lines(image, language)
    return raw, [word for row in rows for word in row]
