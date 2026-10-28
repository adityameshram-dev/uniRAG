import re

def broke_line_wrapping(text):
    table_pattern = re.compile(r"\[TABLE START\].*?\[TABLE END\]", re.DOTALL)
    parts = []
    position = 0

    for match in table_pattern.finditer(text):
        prose = text[position:match.start()]
        prose = re.sub(r"(?<!\n)\n(?!\n)", " ", prose)
        parts.extend((prose.strip(), match.group().strip()))
        position = match.end()

    prose = re.sub(r"(?<!\n)\n(?!\n)", " ", text[position:])
    parts.append(prose.strip())
    return "\n\n".join(part for part in parts if part)

def preserve_paragraphs(text):
    paragraphs = []

    for paragraph in text.split("\n\n"):

        paragraph = paragraph.strip()

        if paragraph:
            paragraphs.append(paragraph)

    return "\n\n".join(paragraphs)