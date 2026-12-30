"""Where the CV's sentences end."""

from __future__ import annotations

import pytest

from cv_forge.render.sentences import sentences_of


@pytest.mark.parametrize(
    "sentence",
    [
        "Advisors: Prof. Marta Patiño and Prof. Ricardo Jiménez (UPM).",
        "Problems when caches (e.g. Coherence) meet persistence (e.g. Hibernate).",
        "Ph.D. in computer science, 11 papers, two US patents.",
        "Improved recall by 5.5% at Yahoo.",
        "No closing mark",
    ],
)
def test_a_sentence_stays_whole(sentence):
    assert sentences_of(sentence) == [sentence]


def test_sentences_part_at_their_closing_marks():
    text = "Built it.  Why? It was needed!\nIt runs on Edge. "
    assert sentences_of(text) == [
        "Built it.",
        "Why?",
        "It was needed!",
        "It runs on Edge.",
    ]


def test_nothing_said_is_no_sentence():
    assert sentences_of(" \n") == []
