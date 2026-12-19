from evals.flashcards.checks import answer_word_count, distinct_question_count


def test_an_answer_counts_one_word_per_whitespace_separated_token() -> None:
    assert answer_word_count("Stock is a  versatile\nfoundation.") == 5


def test_an_empty_answer_has_no_words() -> None:
    assert answer_word_count("   ") == 0


def test_unrelated_questions_are_each_distinct() -> None:
    questions = [
        "What is inspectional reading?",
        "Why does a bounded context need its own language?",
        "Which year did the Winter War begin?",
    ]

    assert distinct_question_count(questions) == 3


def test_a_question_repeated_with_other_casing_and_punctuation_counts_once() -> None:
    questions = ["What is inspectional reading?", "what is Inspectional Reading"]

    assert distinct_question_count(questions) == 1


def test_a_lightly_reworded_question_counts_once() -> None:
    questions = [
        "What are the two steps of inspectional reading?",
        "What are the two stages of inspectional reading?",
    ]

    assert distinct_question_count(questions) == 1


def test_questions_sharing_only_their_opening_words_stay_distinct() -> None:
    questions = [
        "What is the purpose of systematic skimming?",
        "What is the purpose of a bounded context?",
    ]

    assert distinct_question_count(questions) == 2


def test_no_questions_means_no_distinct_questions() -> None:
    assert distinct_question_count([]) == 0
