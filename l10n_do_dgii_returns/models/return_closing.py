"""Stub: the closing entries are not written yet (tests must fail first)."""


class ClosingBuilder:
    def __init__(self, ret):
        self.ret = ret

    def post(self):
        raise NotImplementedError
