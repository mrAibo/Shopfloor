"""Разбор командной строки, один на пробу (probe.py) и права (rights.py): второго не заводить.

Понимается только короткий понятный синтаксис: что не узнано — непонятно (`split` → None).
"""
import os
import re
from typing import NamedTuple

SUB = "‡"                         # на этом месте стояла подстановка $(…) или `…`
SED_PRINT = r"((\d+|\$|/[^/\n]*/)(,(\+?\d+|\$|/[^/\n]*/))?p(;\s*|$))+"
# подстановка — только эти чтения; с `ap.py` в команде проба пускает лишь две строки самого навыка
SUBSTITUTION = (r"\$\((?:git rev-parse(?: (?:--[\w-]+|HEAD))*(?: 2>/dev/null)?(?: \|\| pwd(?: -P)?)?|pwd(?: -P)?)\)")
QUOTED = r"""'[^']*'|"(?:[^"\\$`]|\\.|""" + SUBSTITUTION + r"""|\$(?![\w{(\[@*?#!$-]))*\""""
TOKEN = re.compile(r"""[ \t]*(?:(?P<op>&&|\|\||[;|]|\r?\n)"""
                   r"""|(?P<redirect>[12]?>&[12]|<[ \t]*/dev/null(?![\w./-])|[12]?>>?)"""
                   r"""|(?P<word>(?:%s|%s|[\w./:=,@%%+*?!^\[\]~#-])+))""" % (QUOTED, SUBSTITUTION))
PART = re.compile(r"""'([^']*)'|"((?:\\.|[^"\\])*)"|(%s)|(.)""" % SUBSTITUTION, re.S)
HEREDOC = re.compile(r"""(\s*cat\b[^\n<'"]*(?:'[^'\n]*'|"[^"\n$`\\]*")?[^\n<'"]*)<<(['"]?)(\w+)\2(?=[ \t;&|>]|\r?\n)([^\n<'"]*)\n"""
                     r"""((?:(?!\3\r?$)[^\n]*\n)*)\3\s*""", re.M)       # `cat … <<'EOF'`, тело, EOF и больше ничего


class Unclear(ValueError):
    """Синтаксис вне короткого списка; текст ошибки — причина словами."""


class Word(str):
    mask = False              # в слове есть `*`, `?` или `[` без кавычек: bash подставит на его место имена файлов


class Link(NamedTuple):
    words: list
    targets: list             # куда перенаправлен вывод
    op: str                   # что стоит после звена: && || ; | или "" (конец, перевод строки)


def native(word):
    return re.sub(r"^/([a-zA-Z])(/|$)", r"\1:/", word) if os.name == "nt" else word        # /c/... из Git Bash


def scan(command):
    """→ (звенья, подстановки и маски без кавычек); непонятное — Unclear."""
    found = HEREDOC.fullmatch(command)
    if found and (found[2] or not re.search(r"[$`\\]", found[5])):    # тело — данные; без кавычек bash разбирает и его
        command = found[1] + found[4]
    command = re.sub(r"(?<!\\)\\\n", "", command).rstrip(" \t")        # склейка строк, как её делает bash
    links, words, targets, substitutions, redirect, position = [], [], [], [], False, 0
    while position < len(command):
        found = TOKEN.match(command, position)
        if not found:
            raise Unclear("непонятный знак оболочки %r" % command[position])
        position, kind, text = found.end(), found.lastgroup, found[found.lastgroup]
        if redirect and kind != "word":
            raise Unclear("перенаправление без файла")
        if kind == "redirect":
            if not words:
                raise Unclear("перенаправление в начале звена")
            redirect = "&" not in text and "/dev/null" not in text
        elif kind == "op":
            if words:
                links.append(Link(words, targets, text.strip()))
                words, targets = [], []
            elif text.strip():                                                # пустые строки не мешают
                raise Unclear("пустое звено")
        elif text[0] in "#~":
            raise Unclear("убери комментарий" if text[0] == "#" else "`~` в начале слова")
        else:
            word, masked = "", False
            for single, double, bare, char in PART.findall(text):
                substitutions += [bare] if bare else re.findall(SUBSTITUTION, double)
                if char in ("*", "?", "["):                               # маска тоже подставляет имя
                    substitutions.append(char)
                    masked = True
                double = re.sub(r"""\\(["\\$`])|%s""" % SUBSTITUTION, lambda m: m.group(1) or SUB, double)
                word += single + double + (SUB if bare else char)
            if SUB in word and not re.fullmatch(r"([\w-]+=)?%s(\.\.HEAD)?" % SUB, word):
                raise Unclear("подстановка — только отдельным словом")
            word = Word(word)
            word.mask = masked
            (targets if redirect else words).append(word)
            redirect = False
    if redirect:
        raise Unclear("перенаправление без файла")
    if words:
        links.append(Link(words, targets, ""))
    return links, substitutions


def pieces(command):
    """Команда как написана: [звено, знак, звено, …]; непонятное — вся одним куском."""
    found, start, position = [], 0, 0
    while command[position:].strip(" \t"):
        token = TOKEN.match(command, position)
        if not token:
            return [command]
        position = token.end()
        if token.lastgroup == "op":
            found += [command[start:token.start("op")], token["op"]]
            start = position
    return found + [command[start:]]


def split(command):
    """→ [Link(words, targets, op)] или None, если непонятно."""
    try:
        return scan(command)[0]
    except Unclear:
        return None
