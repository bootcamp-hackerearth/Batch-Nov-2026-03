from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass
class CodeSet:
    code_set_id: str
    system: str
    version: str
    effective_from: date
    effective_to: date


@dataclass
class Code(CodeSet):
    code: str
    description: str
    billable: bool
