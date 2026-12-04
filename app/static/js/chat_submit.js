// Shared client state across the setup form and assistant chat
const studySessionState = {
  extractedPdfText: '',
  messageHistory: [], // Array of { role: "user" | "assistant", content: string }
  currentQuestion: null,
  questions: [],
  currentQuestionIndex: 0,
  questionCount: 1,
};

/**
 * Sends a multipart/form-data POST request to /api/chat and returns the parsed JSON payload.
 *
 * Expected FormData fields by backend /api/chat:
 * - message (required non-empty string)
 * - user_action (optional string: "" or "setup_assistant")
 * - message_history (required valid JSON array string, e.g. "[]")
 * - pdf_file (optional File object)
 * - pdf_text (optional string fallback if pdf_file is omitted)
 */
async function submitToChatApi({
  message,
  userAction = '',
  pdfFile = null,
  pdfText = studySessionState.extractedPdfText,
  messageHistory = studySessionState.messageHistory,
  currentQuestion = studySessionState.currentQuestion,
}) {
  const formData = new FormData();
  formData.append('message', message.trim());
  formData.append('user_action', userAction);
  formData.append('message_history', JSON.stringify(messageHistory));

  if (pdfFile instanceof File && pdfFile.size > 0) {
    formData.append('pdf_file', pdfFile);
  } else if (pdfText) {
    formData.append('pdf_text', pdfText);
  }

  // Include active question context for standard tutor chat turns
  if (currentQuestion && !userAction) {
    formData.append('current_question', JSON.stringify(currentQuestion));
  }

  const response = await fetch('/api/chat', {
    method: 'POST',
    body: formData,
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(data.error || `Request failed with status ${response.status}`);
  }

  // Persist extracted PDF text so follow-up messages don't need to re-upload the PDF
  if (data.extracted_pdf_text) {
    studySessionState.extractedPdfText = data.extracted_pdf_text;
  }

  return data;
}

async function submitToQuestionApi({
  questionType,
  numberOfQuestions = studySessionState.questionCount,
  pdfFile = null,
  pdfText = studySessionState.extractedPdfText,
}) {
  const formData = new FormData();
  formData.append('question_type', questionType);
  formData.append('number_of_questions', String(numberOfQuestions));

  if (pdfFile instanceof File && pdfFile.size > 0) {
    formData.append('pdf_file', pdfFile);
  } else if (pdfText) {
    formData.append('pdf_text', pdfText);
  }

  const response = await fetch('/api/generate_questions', {
    method: 'POST',
    body: formData,
  });
  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(data.error || `Request failed with status ${response.status}`);
  }

  if (data.extracted_pdf_text) {
    studySessionState.extractedPdfText = data.extracted_pdf_text;
  }

  return data;
}

/**
 * Toggles disabled state and spinner visibility on a form's submit button.
 */
function setFormLoading(form, isLoading) {
  const submitBtn = form.querySelector('[data-submit-btn]');
  const spinner = form.querySelector('[data-submit-spinner]');

  if (submitBtn) {
    submitBtn.disabled = isLoading;
    submitBtn.classList.toggle('opacity-60', isLoading);
    submitBtn.classList.toggle('cursor-not-allowed', isLoading);
  }
  if (spinner) {
    spinner.classList.toggle('hidden', !isLoading);
  }
}

/**
 * Displays or clears an inline error banner inside a form.
 */
function setFormError(form, errorMessage = '') {
  const errorBox = form.querySelector('[data-form-error]');
  if (!errorBox) return;

  errorBox.textContent = errorMessage;
  errorBox.classList.toggle('hidden', !errorMessage);
}

/**
 * Handles submission of the PDF / Practice Setup form.
 */
async function handleSetupFormSubmit(event) {
  event.preventDefault();
  const form = event.currentTarget;
  setFormError(form, '');

  const fileInput = form.querySelector('[data-pdf-input]');
  const pdfFile = fileInput?.files?.[0] || null;
  const format = form.querySelector('input[name="format"]:checked')?.value || 'multiple_choice';
  const numQuestions = form.querySelector('select[name="num_questions"]')?.value || '10';
  const difficulty = form.querySelector('select[name="difficulty"]')?.value || 'medium';

  if (!pdfFile && !studySessionState.extractedPdfText) {
    setFormError(form, 'Please upload a PDF or PowerPoint file before continuing.');
    return;
  }

  setFormLoading(form, true);

  try {
    const data =
      format === 'multiple_choice'
        ? await submitToQuestionApi({
            questionType: format,
            numberOfQuestions: Number(numQuestions),
            pdfFile,
          })
        : await submitToChatApi({
            message: `Generate a ${difficulty} ${format.replace('_', ' ')} practice question (${numQuestions} question session) based on the uploaded study material.`,
            pdfFile,
            userAction: '',
          });

    // If the server provided pre-rendered HTML, inject it
    if (data.html) {
      studySessionState.questions = data.reply;
      studySessionState.questionCount = Number(numQuestions);
      studySessionState.currentQuestion = data.reply[0];
      studySessionState.currentQuestionIndex = 0;
      studySessionState.messageHistory = [];
      renderGeneratedQuestion(data.html);
    } else {
      appendChatBubble('assistant', String(data.reply));
    }
  } catch (error) {
    setFormError(form, error.message);
  } finally {
    setFormLoading(form, false);
  }
}

/**
 * Handles submission of the "Message your assistant" sidebar form.
 */
async function handleAssistantChatSubmit(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const textarea = form.querySelector('textarea[name="message"]');
  const userMessage = textarea?.value.trim() || '';

  if (!userMessage) return;

  setFormError(form, '');
  appendChatBubble('user', userMessage);
  textarea.value = '';
  setFormLoading(form, true);

  try {
    const data = await submitToChatApi({
      message: userMessage,
      // Setup assistant only helps with session setup; once a question is
      // active, use the standard tutor reply.
      userAction: studySessionState.currentQuestion ? '' : 'setup_assistant',
    });

    const replyText =
      typeof data.reply === 'string' ? data.reply : JSON.stringify(data.reply, null, 2);

    // Record turn in history for subsequent messages
    studySessionState.messageHistory.push(
      { role: 'user', content: userMessage },
      { role: 'assistant', content: replyText },
    );

    appendChatBubble('assistant', replyText);
  } catch (error) {
    setFormError(form, error.message);
  } finally {
    setFormLoading(form, false);
  }
}

/**
 * Appends a safe text chat bubble to #chat-container.
 */
function appendChatBubble(role, text) {
  const container = document.getElementById('chat-container');
  if (!container) return;

  const wrapper = document.createElement('div');
  wrapper.className =
    role === 'user'
      ? 'flex flex-col items-end ml-auto max-w-[90%]'
      : 'flex flex-col items-start max-w-[95%]';

  const bubble = document.createElement('div');
  bubble.className =
    role === 'user'
      ? 'bg-gray-900 text-white p-4 rounded-2xl rounded-tr-sm shadow-sm text-sm leading-relaxed'
      : 'bg-white border border-gray-200 p-4 rounded-2xl rounded-tl-sm shadow-sm text-sm text-gray-800 leading-relaxed';

  const paragraph = document.createElement('p');
  paragraph.textContent = text;
  bubble.appendChild(paragraph);
  wrapper.appendChild(bubble);

  container.appendChild(wrapper);
  container.scrollTop = container.scrollHeight;
}

/**
 * Clears the chat log (setup or previous-question messages are no longer
 * relevant) and leaves a short starter message for the current question.
 */
function resetChatForQuestion() {
  const container = document.getElementById('chat-container');
  if (!container) return;

  container.replaceChildren();
  appendChatBubble('assistant', 'Ask me for a hint or an explanation about this question.');
}

/**
 * Injects server-rendered question HTML and binds answer-checking handlers.
 */
function renderGeneratedQuestion(htmlString) {
  const target = document.getElementById('setup-form-container');
  if (!target || !htmlString) return;

  target.innerHTML = htmlString;

  resetChatForQuestion();

  showQuestion(0);
  target.querySelectorAll('[data-answer-form]').forEach(initQuestionForm);
}

function showQuestion(index) {
  const target = document.getElementById('setup-form-container');
  if (!target) return;

  target.querySelectorAll('[data-answer-form]').forEach((form, formIndex) => {
    form.classList.toggle('hidden', formIndex !== index);
  });
  studySessionState.currentQuestionIndex = index;
  studySessionState.currentQuestion = studySessionState.questions[index] || null;
}

/**
 * Wires up Submit, Try again, Show answer, and Next question interactions.
 */
function initQuestionForm(form) {
  const submitBtn = form.querySelector('[data-submit-answer-btn]');
  const nextBtn = form.querySelector('[data-next-question-btn]');
  const retryBtn = form.querySelector('[data-retry-btn]');
  const revealBtn = form.querySelector('[data-reveal-btn]');
  const feedbackBox = form.querySelector('[data-answer-feedback]');
  const feedbackTitle = form.querySelector('[data-feedback-title]');
  const feedbackBody = form.querySelector('[data-feedback-body]');
  const incorrectActions = form.querySelector('[data-incorrect-actions]');
  const questionIndex = Number(form.dataset.questionIndex);

  function markOptionCard(key, status) {
    const card = form.querySelector(`[data-option-card="${key}"]`);
    if (!card) return;
    const badge = card.querySelector('[data-option-badge]');

    card.classList.remove(
      'border-gray-200',
      'border-gray-900',
      'bg-gray-50',
      'has-[:checked]:border-gray-900',
      'has-[:checked]:bg-gray-50',
    );

    if (status === 'correct') {
      card.classList.add('border-emerald-600', 'bg-emerald-50/70');
      badge.textContent = 'Correct';
      badge.className =
        'shrink-0 text-xs font-semibold px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800';
    } else if (status === 'incorrect') {
      card.classList.add('border-red-500', 'bg-red-50/70');
      badge.textContent = 'Incorrect';
      badge.className =
        'shrink-0 text-xs font-semibold px-2.5 py-0.5 rounded-full bg-red-100 text-red-800';
    }
  }

  function resetCards() {
    form.querySelectorAll('[data-option-card]').forEach((card) => {
      card.className =
        'border border-gray-200 rounded-xl p-4 flex items-center justify-between gap-3 cursor-pointer hover:border-gray-900 has-[:checked]:border-gray-900 has-[:checked]:bg-gray-50 transition-all';
      const badge = card.querySelector('[data-option-badge]');
      badge.textContent = '';
      badge.className = 'hidden shrink-0 text-xs font-semibold px-2.5 py-0.5 rounded-full';
    });
  }

  function setInputsDisabled(disabled) {
    form.querySelectorAll('input[name="selected_option"]').forEach((input) => {
      input.disabled = disabled;
    });
  }

  // 1. Check selected option on Submit
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    const selectedInput = form.querySelector('input[name="selected_option"]:checked');
    const question = studySessionState.questions[questionIndex];
    const correctKey = question?.correct_answer;

    if (!selectedInput || !correctKey) return;
    studySessionState.currentQuestion = question;

    const chosenKey = selectedInput.value;
    const isCorrect = chosenKey === correctKey;

    resetCards();
    setInputsDisabled(true);
    submitBtn.classList.add('hidden');
    nextBtn.classList.remove('hidden');
    feedbackBox.classList.remove('hidden');

    if (isCorrect) {
      markOptionCard(chosenKey, 'correct');
      feedbackBox.className =
        'rounded-xl border border-emerald-200 bg-emerald-50/60 p-4 text-sm text-emerald-900 space-y-2';
      feedbackTitle.textContent = 'Correct!';
      feedbackBody.textContent = 'Nice work — you selected the right answer.';
      incorrectActions.classList.add('hidden');
    } else {
      markOptionCard(chosenKey, 'incorrect');
      feedbackBox.className =
        'rounded-xl border border-red-200 bg-red-50/60 p-4 text-sm text-red-900 space-y-3';
      feedbackTitle.textContent = 'Not quite';
      feedbackBody.textContent =
        'That answer is incorrect. You can try again before revealing the answer.';
      incorrectActions.classList.remove('hidden');
    }
  });

  // 2. Allow student to retry without revealing the correct option
  retryBtn?.addEventListener('click', () => {
    resetCards();
    setInputsDisabled(false);
    const checked = form.querySelector('input[name="selected_option"]:checked');
    if (checked) checked.checked = false;

    feedbackBox.classList.add('hidden');
    nextBtn.classList.add('hidden');
    submitBtn.classList.remove('hidden');
  });

  // 3. Reveal the correct answer on demand
  revealBtn?.addEventListener('click', () => {
    const question = studySessionState.questions[questionIndex];
    const correctKey = question?.correct_answer;
    if (!correctKey) return;

    studySessionState.currentQuestion = question;
    markOptionCard(correctKey, 'correct');
    incorrectActions.classList.add('hidden');
    feedbackBody.textContent = `The correct answer is ${correctKey}.`;
  });

  // 4. Generate another question using the cached PDF text
  nextBtn?.addEventListener('click', async () => {
    nextBtn.disabled = true;
    nextBtn.textContent = 'Loading next...';

    try {
      if (questionIndex + 1 < studySessionState.questions.length) {
        showQuestion(questionIndex + 1);
        return;
      }

      const data = await submitToQuestionApi({
        questionType: 'multiple_choice',
        numberOfQuestions: studySessionState.questionCount,
      });

      if (data.html) {
        studySessionState.questions = data.reply;
        studySessionState.currentQuestion = data.reply[0];
        studySessionState.currentQuestionIndex = 0;
        studySessionState.messageHistory = [];
        renderGeneratedQuestion(data.html);
      }
    } catch (error) {
      feedbackBox.classList.remove('hidden');
      feedbackTitle.textContent = 'Could not load next question';
      feedbackBody.textContent = error.message;
      nextBtn.disabled = false;
      nextBtn.textContent = 'Next question →';
    }
  });
}

function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

// Bind handlers on page load
document.addEventListener('DOMContentLoaded', () => {
  const setupForm = document.querySelector('[data-setup-form]');
  if (setupForm) {
    setupForm.addEventListener('submit', handleSetupFormSubmit);
  }

  const chatForm = document.querySelector('[data-chat-form]');
  if (chatForm) {
    chatForm.addEventListener('submit', handleAssistantChatSubmit);

    // Enter sends the message; Shift+Enter inserts a newline
    const chatTextarea = chatForm.querySelector('textarea[name="message"]');
    chatTextarea?.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
      event.preventDefault();
      if (chatForm.querySelector('[data-submit-btn]')?.disabled) return; // request in flight
      chatForm.requestSubmit();
    });
  }
});
