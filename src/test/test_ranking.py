import pytest

from api.ranking import (
    MAX_BRACKET,
    STARTING_ELO,
    bracket_for,
    elo_after_match,
    progress_in_rank,
    rank_info,
    rank_name,
)


@pytest.mark.parametrize('elo, bracket', [
    (200, 0), (299, 0), (300, 1), (450, 2), (600, 4), (5000, MAX_BRACKET), (0, 0),
])
def test_bracket_for(elo, bracket):
    assert bracket_for(elo) == bracket


def test_rank_name():
    assert rank_name(0) == 'Bronze'
    assert rank_name(MAX_BRACKET) == 'Diamond'


@pytest.mark.parametrize('bracket', [-1, MAX_BRACKET + 1])
def test_rank_name_rejects_unknown_bracket(bracket):
    with pytest.raises(ValueError):
        rank_name(bracket)


def test_progress_in_rank():
    assert progress_in_rank(250) == 50
    assert progress_in_rank(300) == 0
    assert progress_in_rank(700) is None


def test_elo_after_win_and_loss():
    assert elo_after_match(300, won=True) == 320
    assert elo_after_match(300, won=False) == 280


def test_elo_never_drops_below_starting_elo():
    assert elo_after_match(STARTING_ELO, won=False) == STARTING_ELO
    assert elo_after_match(210, won=False) == STARTING_ELO


def test_rank_info():
    assert rank_info(320) == {
        'elo': 320,
        'bracket': 1,
        'rank': 'Silver',
        'progress': 20,
    }
