import { useState, type FormEvent } from 'react';
import type { ChatFeedbackValue } from '../../types/chat';

export interface ChatFeedbackBarProps {
  messageId: number;
  feedback: ChatFeedbackValue | null;
  feedbackNote: string | null;
  isPending: boolean;
  errorMessage: string | null;
  onSubmitFeedback: (
    messageId: number,
    value: ChatFeedbackValue,
    note?: string | null,
  ) => Promise<void>;
}

export function ChatFeedbackBar({
  messageId,
  feedback,
  feedbackNote,
  isPending,
  errorMessage,
  onSubmitFeedback,
}: ChatFeedbackBarProps) {
  const [showNoteForm, setShowNoteForm] = useState(false);
  const [noteDraft, setNoteDraft] = useState(feedbackNote ?? '');

  const handleClickValue = async (value: ChatFeedbackValue) => {
    await onSubmitFeedback(messageId, value);
    if (value === 'unhelpful') {
      setShowNoteForm(true);
    } else {
      setShowNoteForm(false);
    }
  };

  const handleSaveNote = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cleaned = noteDraft.trim();
    if (!cleaned) {
      setShowNoteForm(false);
      return;
    }
    await onSubmitFeedback(messageId, 'unhelpful', cleaned);
    setShowNoteForm(false);
  };

  return (
    <div className="pt-1.5 border-t border-stone-100 space-y-1.5 text-[11px] text-stone-500">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            aria-pressed={feedback === 'helpful'}
            disabled={isPending}
            onClick={() => void handleClickValue('helpful')}
            className={`rounded-md px-2 py-0.5 border transition-colors disabled:opacity-50 ${
              feedback === 'helpful'
                ? 'border-brand bg-brand-soft text-brand font-semibold'
                : 'border-stone-200 hover:border-stone-300 text-stone-600'
            }`}
          >
            Hữu ích
          </button>
          <button
            type="button"
            aria-pressed={feedback === 'unhelpful'}
            disabled={isPending}
            onClick={() => void handleClickValue('unhelpful')}
            className={`rounded-md px-2 py-0.5 border transition-colors disabled:opacity-50 ${
              feedback === 'unhelpful'
                ? 'border-cancel-text bg-cancel-bg text-cancel-text font-semibold'
                : 'border-stone-200 hover:border-stone-300 text-stone-600'
            }`}
          >
            Không hữu ích
          </button>
        </div>

        {feedback && !errorMessage && (
          <span className="text-[10px] text-brand">
            {feedbackNote ? 'Đã gửi góp ý' : 'Đã ghi nhận đánh giá'}
          </span>
        )}
      </div>

      {showNoteForm && feedback === 'unhelpful' && (
        <form
          onSubmit={(e) => void handleSaveNote(e)}
          className="flex items-center gap-1.5"
        >
          <input
            type="text"
            value={noteDraft}
            onChange={(e) => setNoteDraft(e.target.value)}
            maxLength={300}
            disabled={isPending}
            aria-label="Góp ý thêm cho câu trả lời chưa hữu ích"
            placeholder="Góp ý ngắn để chúng em cải thiện (tùy chọn)..."
            className="flex-1 rounded-lg border border-stone-200 bg-cream px-2.5 py-1 text-[11px] text-stone-800 placeholder:text-stone-400 focus:border-brand focus:outline-none"
          />
          <button
            type="submit"
            disabled={isPending}
            className="rounded-lg bg-brand px-2.5 py-1 text-[10px] font-semibold text-white hover:bg-brand-dark disabled:opacity-50"
          >
            Gửi góp ý
          </button>
        </form>
      )}

      {errorMessage && (
        <p role="alert" className="text-[10px] text-rose-700">
          {errorMessage}
        </p>
      )}
    </div>
  );
}
