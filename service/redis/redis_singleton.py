import threading

class Singleton(type):
    _instances = {}
    _lock = threading.Lock()

    def __call__(cls, *args, **kwargs):
        if cls not in Singleton._instances:
            with Singleton._lock:
                if cls not in Singleton._instances:
                    instance = super().__call__(*args, **kwargs)
                    Singleton._instances[cls] = instance
        return Singleton._instances[cls]