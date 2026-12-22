"""Template of a sandboxed algorithm: one JSON request in, one answer out, in a process of its own.

It has no network, no files, no other processes and no memory between two calls. Only the Python standard library
is importable. Copy it to algorithm_<number>_<name>.py, then:  python main.py --sandbox algorithm/algorithm_1001_reverse.py
"""
PLUGIN = {                                   # read by the bot without running this file; a plain literal
    "number": 1001,
    "name": "reverse",
    "description": "برعکس کردنِ یک نوشته",
    "triggers": ["برعکس کن", "برعکسش کن"],      # only messages with one of these words reach the algorithm
}


def answer(request):
    # request: text, plain, kind; plus history and facts when the operator permitted them
    text = request["plain"].split("کن", 1)[1].strip()
    return {"response": text[::-1], "confidence": 0.9} if text else None      # None: another algorithm answers
