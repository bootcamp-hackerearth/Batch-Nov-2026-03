from functools import wraps
import time


def timing(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        start = time.time()
        result = func(*args, **kwargs)
        end = time.time()

        print("Execution time:", end - start, "seconds")

        return result

    return wrapper
