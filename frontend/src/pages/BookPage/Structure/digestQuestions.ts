/** A Chapter Digest question is answered once its answer has any non-blank text. */
export const isAnswered = (userAnswer: string) => userAnswer.trim() !== '';

/** How many of a Chapter Digest's questions are answered, of how many. */
export interface QuestionCount {
  answered: number;
  total: number;
}
