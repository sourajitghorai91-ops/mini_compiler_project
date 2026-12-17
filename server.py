#!/usr/bin/env python3
"""
Tiny-C Full-Stack Mini Compiler Server & CLI
============================================
Provides:
  - REST API endpoints:
      GET  /              -> Serves the interactive Tiny-C Studio Web IDE
      GET  /api/health    -> Server health & compiler version info
      GET  /api/examples  -> Built-in Tiny-C sample programs
      POST /api/compile   -> Runs the 6-stage Tiny-C compiler & VM execution
  - CLI Mode:
      python3 server.py --compile path/to/file.c
      python3 server.py --serve --port 8080
"""
import argparse
import json
import os
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Dict, Any

from compiler import compile_and_run

EXAMPLES = [
    {
        "id": "fibonacci",
        "title": "1. Recursive Fibonacci & Constant Folding",
        "description": "Demonstrates recursion, conditionals, constant folding (2 + 3 * 4), and printf formatting.",
        "code": """#include <stdio.h>

// Recursive Fibonacci in Tiny-C
int fib(int n) {
    if (n <= 1) {
        return n;
    }
    return fib(n - 1) + fib(n - 2);
}

int main() {
    int limit = 2 + 2 * 3; // Constant-folded to 8 by optimizer
    printf("Fibonacci sequence up to n = %d:\\n", limit);
    for (int i = 0; i <= limit; i++) {
        int val = fib(i);
        printf("fib(%d) = %d\\n", i, val);
    }
    return 0;
}"""
    },
    {
        "id": "bubblesort",
        "title": "2. Bubble Sort with 1D Arrays",
        "description": "Sorts an integer array in-place using nested loops and array indexing.",
        "code": """// In-place Bubble Sort on a 1D integer array
int main() {
    int arr[6] = {64, 25, 12, 22, 11, 90};
    int n = 6;

    for (int i = 0; i < n - 1; i++) {
        for (int j = 0; j < n - i - 1; j++) {
            if (arr[j] > arr[j + 1]) {
                int temp = arr[j];
                arr[j] = arr[j + 1];
                arr[j + 1] = temp;
            }
        }
    }

    printf("Sorted array elements:\\n");
    for (int k = 0; k < n; k++) {
        printf("arr[%d] = %d\\n", k, arr[k]);
    }
    return 0;
}"""
    },
    {
        "id": "primes",
        "title": "3. Prime Number Sieve & GCD",
        "description": "Computes Greatest Common Divisor (Euclidean algorithm) and lists prime numbers.",
        "code": """// Euclidean GCD & Prime Checker
int gcd(int a, int b) {
    while (b != 0) {
        int r = a % b;
        a = b;
        b = r;
    }
    return a;
}

int is_prime(int num) {
    if (num < 2) return 0;
    for (int d = 2; d * d <= num; d++) {
        if (num % d == 0) return 0;
    }
    return 1;
}

int main() {
    int g = gcd(252, 105);
    printf("GCD(252, 105) = %d\\n", g);
    printf("Primes up to 30:\\n");
    for (int n = 2; n <= 30; n++) {
        if (is_prime(n)) {
            printf("Prime: %d\\n", n);
        }
    }
    return 0;
}"""
    }
]


class CompilerRequestHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: Dict[str, Any], status: int = 200):
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send_json({"ok": True})

    def do_GET(self):
        if self.path == "/api/health":
            self._send_json({"status": "ok", "compiler": "Tiny-C v2.0", "stages": 6})
        elif self.path == "/api/examples":
            self._send_json({"examples": EXAMPLES})
        else:
            static_index = os.path.join(os.path.dirname(__file__), "static", "index.html")
            if os.path.exists(static_index):
                content = open(static_index, "rb").read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
            else:
                self._send_json({"message": "Tiny-C Compiler API Server running."}, 200)

    def do_POST(self):
        if self.path == "/api/compile":
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                self._send_json({"error": "Invalid JSON body"}, 400)
                return
            source = data.get("source", "")
            optimize = bool(data.get("optimize", True))
            res = compile_and_run(source, optimize=optimize)
            self._send_json(res, 200)
        else:
            self._send_json({"error": "Not found"}, 404)


def main():
    parser = argparse.ArgumentParser(description="Tiny-C Full-Stack Mini Compiler")
    parser.add_argument("--compile", help="Path to a Tiny-C (.c) source file to compile & run")
    parser.add_argument("--no-opt", action="store_true", help="Disable TAC constant folding & dead temp optimization")
    parser.add_argument("--serve", action="store_true", help="Launch the Full-Stack HTTP REST API + Web IDE server")
    parser.add_argument("--port", type=int, default=8080, help="Port for --serve (default: 8080)")
    args = parser.parse_args()

    if args.compile:
        with open(args.compile, "r", encoding="utf-8") as f:
            source = f.read()
        res = compile_and_run(source, optimize=not args.no_opt)
        print("=== DIAGNOSTICS ===")
        for d in res["diagnostics"]:
            print(f"[{d['severity'].upper()}] {d['phase']} (Line {d['line']}): {d['message']}")
        if res["success"]:
            print("\n=== THREE-ADDRESS CODE (OPTIMIZED) ===")
            print("\n".join(res["ir_optimized"]))
            print("\n=== PROGRAM OUTPUT ===")
            print(res["execution"]["output"], end="")
            print(f"\n[Exited with code {res['execution']['exitCode']} in {res['execution']['stepsExecuted']} steps]")
        else:
            sys.exit(1)
    elif args.serve:
        server = HTTPServer(("0.0.0.0", args.port), CompilerRequestHandler)
        print(f"Tiny-C Full-Stack Studio running on http://localhost:{args.port}")
        server.serve_forever()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
