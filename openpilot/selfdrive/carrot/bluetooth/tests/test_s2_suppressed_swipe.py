"""Offline checks for a cancelled S2 swipe. No CAN or command writer."""
from openpilot.selfdrive.carrot.bluetooth.model import Decoder


def swipe(decoder, blocked):
  tokens = []
  for index, (kind, code, value) in enumerate((
      (3, 0, 100), (3, 1, 500), (1, 330, 1), (0, 0, 0),
      (3, 0, 400), (0, 0, 0), (1, 330, 0), (0, 0, 0))):
    tokens.extend(decoder.feed(kind, code, value, 10. + index * .01))
    if blocked:
      decoder.cancel_holds()
  return tokens


def make_decoder():
  return Decoder('generic', {'swipe:x+': 'blinkerLeft'},
                 gestures={'double': False, 'long': False})


def test_blocked_swipe_reports_input_without_command():
  decoder = make_decoder()
  assert swipe(decoder, blocked=True) == []
  assert decoder.suppressed_swipe == 'swipe:x+'


def test_ordinary_swipe_is_unchanged():
  decoder = make_decoder()
  assert swipe(decoder, blocked=False) == ['swipe:x+']
  assert decoder.suppressed_swipe is None
