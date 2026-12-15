from fractions import Fraction as F
from physics.engine import work_limits
def test_limits():
    assert work_limits({'a':F(1)},100)[1:] == (False,None,False)
    assert work_limits({'a':F(1,2),'b':F(1,2)},.5)[1:][0] is True
    assert not work_limits({'a':F(1,2),'b':F(1,2)},.5)[3]
    assert work_limits({'a':F(1,2),'b':F(1,2)},.8)[3]

import unittest
class V56WorkLimits(unittest.TestCase):
    def test_physical_limits(self):
        test_limits()
