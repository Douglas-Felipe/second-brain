class LoginRequired(Exception):
    pass


class WrongPassword(Exception):
    pass


class TooManyAttempts(Exception):
    pass


class ReadOnlyDemo(Exception):
    pass
