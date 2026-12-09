"""Explicit opt-in contract for an author-supplied Bakmaev implementation."""
import re
from .engine import BUILTIN_SOURCE, resolve_template


def supports_bakmaev(source):
    if source == BUILTIN_SOURCE:
        return False
    try:
        text = resolve_template(source).read_text()
    except (OSError, ValueError):
        return False
    marker = re.search(r'(?im)^[c*!]\s*RBHG_LOCAL_BAKMAEV_RADIATION\s*$', text)
    code = ''.join(line.split('!', 1)[0] for line in text.splitlines()
                   if line and line[0] not in 'cC*!')
    branch = re.search(r'\bif\s*\([^)]*\bhypgeom_radiation\b', code, re.I)
    return bool(marker and branch)


def validate_radiation_source(config):
    if config['HYPGEOM_RADIATION'] and not supports_bakmaev(config['FORTRAN_TEMPLATE']):
        raise ValueError('Bakmaev internal radiation is not implemented in the selected source. '
                         'Choose Off or Mo and Tsai, or select a Fortran version implementing '
                         'hypgeom_radiation and declaring c RBHG_LOCAL_BAKMAEV_RADIATION.')
