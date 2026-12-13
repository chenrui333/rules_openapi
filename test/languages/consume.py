"""Exercise the generated package with its real runtime dependencies."""

import json
import unittest

from openapi_client import Widget
from pydantic import ValidationError


class WidgetTest(unittest.TestCase):
    def test_round_trip(self):
        self.assertEqual(Widget(serial='ABC').to_dict(), {'serial': 'ABC'})
        for note in (None, 'ready'):
            with self.subTest(note=note):
                wire = {'serial': 'ABC', 'note': note}
                widget = Widget.from_json(json.dumps(wire))
                self.assertEqual(widget.serial, 'ABC')
                self.assertEqual(widget.note, note)
                self.assertEqual(json.loads(widget.to_json()), wire)

    def test_invalid_fields(self):
        for wire, field in [
            ({}, 'serial'),
            ({'serial': None}, 'serial'),
            ({'serial': 123}, 'serial'),
            ({'serial': 'ABC', 'note': False}, 'note'),
        ]:
            with self.subTest(wire=wire):
                with self.assertRaises(ValidationError) as error:
                    Widget.from_dict(wire)
                self.assertEqual(error.exception.errors()[0]['loc'], (field,))


if __name__ == '__main__':
    unittest.main()
