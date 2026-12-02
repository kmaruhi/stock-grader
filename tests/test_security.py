"""Limitation des essais de codes : par visiteur et pour tout le site (horloge simulée)."""

from security import GLOBAL_LIMIT, PER_VISITOR_LIMIT, PER_VISITOR_WINDOW, Throttle, wait_message


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def test_a_visitor_is_blocked_after_eight_wrong_codes_then_released():
    clock = Clock()
    throttle = Throttle(now=clock)
    for _ in range(PER_VISITOR_LIMIT - 1):
        throttle.failure("ip:1.2.3.4")
    assert throttle.wait_seconds("ip:1.2.3.4") == 0
    throttle.failure("ip:1.2.3.4")
    assert throttle.wait_seconds("ip:1.2.3.4") > 0
    assert throttle.wait_seconds("ip:5.6.7.8") == 0  # les autres élèves ne sont pas gênés
    clock.t += PER_VISITOR_WINDOW + 1
    assert throttle.wait_seconds("ip:1.2.3.4") == 0


def test_a_success_clears_the_visitor_counter():
    throttle = Throttle(now=Clock())
    for _ in range(PER_VISITOR_LIMIT - 1):
        throttle.failure("ip:1.2.3.4")
    throttle.success("ip:1.2.3.4")
    throttle.failure("ip:1.2.3.4")
    assert throttle.wait_seconds("ip:1.2.3.4") == 0


def test_a_mass_attack_from_many_addresses_pauses_everyone():
    throttle = Throttle(now=Clock())
    for i in range(GLOBAL_LIMIT):
        throttle.failure(f"ip:10.0.{i // 250}.{i % 250}")
    assert throttle.wait_seconds("ip:192.168.1.1") > 0


def test_wait_message_is_in_minutes():
    assert wait_message(30) == "Trop d'essais incorrects : réessaie dans 1 minute."
    assert wait_message(900) == "Trop d'essais incorrects : réessaie dans 15 minutes."
