# lxml.etree is compiled, so pyright cannot read it. Every name it exports is left untyped.
from _typeshed import Incomplete

def __getattr__(name: str) -> Incomplete: ...
