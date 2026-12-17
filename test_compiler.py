"""Automated Test Suite for the 6-Stage Tiny-C Compiler."""
import unittest
from compiler import compile_and_run

class TestTinyCCompiler(unittest.TestCase):
    def test_recursive_fibonacci_and_optimizer(self):
        code = """
        int fib(int n) {
            if (n <= 1) return n;
            return fib(n - 1) + fib(n - 2);
        }
        int main() {
            int k = 2 + 3 * 2;
            int ans = fib(k);
            printf("fib(%d)=%d\\n", k, ans);
            return ans;
        }
        """
        res = compile_and_run(code, optimize=True)
        self.assertTrue(res["success"], msg=f"Diagnostics: {res['diagnostics']}")
        self.assertEqual(res["execution"]["output"], "fib(8)=21\n")
        self.assertEqual(res["execution"]["exitCode"], 21)
        self.assertGreaterEqual(res["optimization_stats"]["folded"], 2)

    def test_array_bubble_sort(self):
        code = """
        int main() {
            int arr[5] = {9, 3, 7, 1, 5};
            for (int i = 0; i < 4; i++) {
                for (int j = 0; j < 4 - i; j++) {
                    if (arr[j] > arr[j + 1]) {
                        int t = arr[j];
                        arr[j] = arr[j + 1];
                        arr[j + 1] = t;
                    }
                }
            }
            for (int k = 0; k < 5; k++) {
                printf("%d ", arr[k]);
            }
            return 0;
        }
        """
        res = compile_and_run(code)
        self.assertTrue(res["success"])
        self.assertEqual(res["execution"]["output"], "1 3 5 7 9 ")

    def test_semantic_errors_detected(self):
        code = """
        int add(int a, int b) {
            return a + b;
        }
        int main() {
            int x = undeclared_var + 1;
            int y = add(10);
            int z = 100 / 0;
            break;
            return 0;
        }
        """
        res = compile_and_run(code)
        self.assertFalse(res["success"])
        messages = " | ".join(d["message"] for d in res["diagnostics"])
        self.assertIn("Undeclared identifier 'undeclared_var'", messages)
        self.assertIn("expects 2 argument(s), but 1 provided", messages)
        self.assertIn("Division or modulo by constant zero", messages)
        self.assertIn("'break' statement not within a loop", messages)


if __name__ == "__main__":
    unittest.main()
