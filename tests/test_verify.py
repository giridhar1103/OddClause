from clauselight import verify

TEXT = ("Client may terminate this Agreement on thirty (30) days\nwritten notice without cause. "
        "The non-\nexclusive licence ends on “termination” of this Agreement.")


def test_quote_survives_line_breaks_and_curly_quotes():
    (a, b), = verify.find('on thirty (30) days written notice', TEXT, 0, len(TEXT))
    assert TEXT[a:b] == "on thirty (30) days\nwritten notice"
    assert verify.find('non-exclusive licence ends on "termination"', TEXT, 0, len(TEXT))


def test_changed_words_are_rejected():
    assert verify.find("on sixty (60) days written notice", TEXT, 0, len(TEXT)) is None
    assert verify.find("Client shall terminate this Agreement", TEXT, 0, len(TEXT)) is None


def test_quote_outside_the_cited_passage_is_rejected():
    assert verify.find("exclusive licence ends", TEXT, 0, 40) is None


def test_ellipsis_needs_every_part_in_order():
    assert len(verify.find("Client may terminate ... without cause", TEXT, 0, len(TEXT))) == 2
    assert verify.find("without cause ... Client may terminate", TEXT, 0, len(TEXT)) is None


def test_trivial_quotes_prove_nothing():
    assert verify.find("the", TEXT, 0, len(TEXT)) is None


def test_numbers_must_come_from_the_source():
    assert verify.untraced_numbers("Ends on 30 days' notice", TEXT) == []
    assert verify.untraced_numbers("Ends on 45 days' notice", TEXT) == ["45"]
    assert verify.untraced_numbers("Pay $1,500,000", "a fee of $1,500,000.") == []
    assert verify.untraced_numbers("after 3 years", "for three years") == []
