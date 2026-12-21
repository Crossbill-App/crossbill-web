/** A Chapter Digest question is answered once its answer has any non-blank text. */
export const isAnswered = (userAnswer: string) => userAnswer.trim() !== '';
