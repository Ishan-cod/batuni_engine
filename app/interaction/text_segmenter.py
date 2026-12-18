import re


class SentenceSegmenter:

    ABBREVIATIONS = {
        "mr.", "mrs.", "ms.", "dr.", "prof.",
        "e.g.", "i.e.", "etc.", "vs.", "approx.",
        "u.s.", "u.k.", "inc.", "ltd.", "ph.d.",
    }

    CLOSING_CHARS = "\"'”’)]}"

    def __init__(self):
        self.buffer = ""

    def _is_abbreviation(self, index: int) -> bool:
        prefix = self.buffer[:index + 1]

        match = re.search(
            r"([a-zA-Z]+(?:\.[a-zA-Z]+)*)\.$",
            prefix,
        )

        if not match:
            return False

        token = (match.group(1) + ".").lower()

        if token in self.ABBREVIATIONS:
            return True

        # Avoid splitting initials such as "A. Smith".
        return len(token) == 2 and token[0].isalpha()

    def feed(self, text: str, final: bool = False) -> list[str]:

        self.buffer += text
        sentences = []

        while True:
            boundary = None

            for i, char in enumerate(self.buffer):

                if char not in ".!?":
                    continue

                if char == ".":
                    # Decimal numbers, e.g. 3.14.
                    if (
                        i > 0
                        and i + 1 < len(self.buffer)
                        and self.buffer[i - 1].isdigit()
                        and self.buffer[i + 1].isdigit()
                    ):
                        continue

                    # Ellipsis.
                    if (
                        i + 1 < len(self.buffer)
                        and self.buffer[i + 1] == "."
                    ):
                        continue

                    if self._is_abbreviation(i):
                        continue

                end = i + 1

                while (
                    end < len(self.buffer)
                    and self.buffer[end] in self.CLOSING_CHARS
                ):
                    end += 1

                # Wait for whitespace or final flush.
                if end < len(self.buffer):
                    if not self.buffer[end].isspace():
                        continue
                elif not final:
                    continue

                boundary = end
                break

            if boundary is None:
                break

            sentence = self.buffer[:boundary].strip()

            if sentence:
                sentences.append(sentence)

            self.buffer = self.buffer[boundary:].lstrip()

        if final and self.buffer.strip():
            sentences.append(self.buffer.strip())
            self.buffer = ""

        return sentences