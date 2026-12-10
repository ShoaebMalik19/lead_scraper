"""`python -m leadgen dev <command>`: works only on data/dev.db. (Being built.)"""


def prepare(con):
    pass


def register(sub):
    s = sub.add_parser("stats", help="What's in the dev database")
    s.set_defaults(fn=lambda con, a: print("Dev scraper: coming next."))
