def add(a, b):
    return a + b


def factorial(n):
    if n < 0:
        raise ValueError("n must be non-negative")
    result = 1
    for i in range(2, n + 1):
        result *= i
    return result


def is_palindrome(s):
    cleaned = "".join(ch.lower() for ch in s if ch.isalnum())
    return cleaned == cleaned[::-1]


def fibonacci(n):
    a, b = 0, 1
    result = []
    for _ in range(n):
        result.append(a)
        a, b = b, a + b
    return result


def reverse_words(sentence):
    return " ".join(sentence.split()[::-1])


def count_vowels(s):
    return sum(1 for ch in s.lower() if ch in "aeiou")


def average(numbers):
    # Ошибка 1: деление на ноль для пустого списка
    return sum(numbers) / len(numbers)


def find_max(numbers):
    # Ошибка 2: начальное значение 0 даёт неверный результат для отрицательных чисел
    max_value = 0
    for n in numbers:
        if n > max_value:
            max_value = n
    return max_value


def merge_dicts(d1, d2):
    # Ошибка 3: изменяет d1 на месте и использует несуществующий метод
    d1.extend(d2)
    return d1


def is_prime(n):
    if n < 2:
        return False
    for i in range(2, int(n ** 0.5) + 1):
        if n % i == 0:
            return False
    return True
