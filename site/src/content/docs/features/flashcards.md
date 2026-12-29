---
title: Flashcards
description: Making question-and-answer cards from highlights, chapters and notes, reviewing them with spaced repetition, and syncing them to Anki.
---

A **flashcard** is a question-and-answer card made from a highlight, a chapter
or a note.

## Making flashcards

You make a flashcard from the material it is about:

- **Highlight**: open the highlight and go to its Flashcards tab.
- **Chapter**: open the chapter in the Structure tab and go to its Flashcards
  tab.
- **Note**: add a flashcard from the note.

Write a question and an answer. The card is linked to the highlight, chapter or
note you made it from.

### AI suggestions

You can ask the AI to **suggest flashcards** for a highlight or a chapter. You
go through the suggestions one at a time and accept, edit or reject each.
Editing lets you change the question and answer first. Crossbill saves a
flashcard only when you accept a suggestion or save it after editing.

You can also ask the assistant for flashcards while you discuss a chapter or a
comprehension question, for example "make a flashcard of that" or "make
flashcards from my highlights". In a quiz you can ask for "flashcards of the
ones I got wrong". The quiz then continues. The assistant can read the
highlights, notes and flashcards you already have in the chapter.

The suggestions appear under the reply:

- A suggestion made from a highlight is saved as that highlight's flashcard. The
  others are saved as the chapter's.
- Click **Save all** to save them together.
- Suggestions you have not saved are lost when you close the discussion or quiz.

AI suggestions need an AI provider. See [Chapter digests](../chapter-digests/).

## Browsing a book's flashcards

A book's **Flashcards** tab lists all its cards, grouped by chapter. Cards that
are not linked to a chapter have their own group. Click a card to show its
answer.

You can:

- search the cards by question or answer text
- sort them newest or oldest first
- filter them by tag. A card has the tags of the highlight it was made from.
- edit or delete a card

## Reviewing flashcards

Crossbill schedules your flashcards with spaced repetition. Each card has a due
date. When you rate a card, Crossbill sets its next due date: soon if you
forgot it, and further away each time you remember it. The schedule uses the
FSRS algorithm and aims for 90% recall.

A new card is due right away.

### Starting a review

- **Landing page**: when cards are due, the **Waiting for you** section shows
  how many, with covers of the books they come from. Click **Start review** to review the due cards of all
  your books.
- **Book's Flashcards tab**: the **Review** button shows how many of the book's
  cards are due. It reviews that book only.
- **KOReader**: see [Reviewing on KOReader](#reviewing-on-koreader).

Cards you have reviewed before come first, starting with the one you are most
likely to have forgotten. New cards come after them.

### Rating a card

Each card shows its book and chapter, and its question. Click **Show answer**,
or press Space or Enter. Then rate how well you remembered it:

| Rating    | Key | Meaning                              |
| --------- | --- | ------------------------------------ |
| **Again** | 1   | You did not remember it.             |
| **Hard**  | 2   | You remembered it with effort.       |
| **Good**  | 3   | You remembered it.                   |
| **Easy**  | 4   | You remembered it without effort.    |

Each button shows when the card will be due next if you pick it. A card you
rate **Again** comes back after 8 hours. A rating cannot be undone.

The review ends with **All caught up** when no cards are left.

### Suspending a card

Click **Suspend** to take a card out of review. Use it for cards you no longer
want to study, or that need rewriting. You can click **Undo** right after.

A suspended card stays in the book's **Flashcards** tab marked **Suspended**.
To put it back into review, click its **Unsuspend flashcard** button.

### Reviewing on KOReader

The [KOReader plugin](../../integrations/koreader/) can show the open book's
due cards on the e-reader. You rate them with the same four ratings and can
suspend them. The plugin saves your ratings on the device and sends them to
Crossbill at the next sync.

To review when you start reading, open the book's **Flashcards** tab and turn
on **Review due flashcards when I start reading**. The review then opens when
you open the book or wake the device, at most once every 8 hours per book.

You can also review any book from **Menu → Tools → Crossbill → Review
flashcards**, or with a gesture set to the **Crossbill flashcard review**
action.

## Studying in Anki

The [Anki add-on](../../integrations/anki/) syncs your flashcards into Anki.
Ratings you give in Anki do not come back to Crossbill. Anki and Crossbill keep
separate schedules for the same cards.
