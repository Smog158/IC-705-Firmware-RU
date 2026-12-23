import unittest

from tools.probe_705_e141_disasm import decode_a32, sign_extend


class E141DisassemblyTests(unittest.TestCase):
    def test_signed_branch_target(self):
        self.assertEqual(sign_extend(0xFFFFFF, 24), -1)
        self.assertEqual(decode_a32(0xEBFFFFFE, 0x1000), "bl 0x00001000")

    def test_function_prologue_push(self):
        self.assertEqual(decode_a32(0xE92D40F0, 0x2000), "push {r4, r5, r6, r7, lr}")

    def test_return_and_stack_restore(self):
        self.assertEqual(decode_a32(0xE8BD80F0, 0x2000), "pop {r4, r5, r6, r7, pc}")
        self.assertEqual(decode_a32(0xE12FFF1E, 0x2000), "bx lr")

    def test_mov_immediate(self):
        self.assertEqual(decode_a32(0xE3A00001, 0x2000), "mov r0, #0x1")

    def test_unsupported_is_preserved(self):
        self.assertEqual(decode_a32(0xEE000010, 0x2000), ".word 0xEE000010")


if __name__ == "__main__":
    unittest.main()
