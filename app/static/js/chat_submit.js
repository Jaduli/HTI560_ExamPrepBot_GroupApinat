// Shared client state across the setup form and assistant chat
const studySessionState = {
  extractedPdfText: '',
  messageHistory: [], // Array of { role: "user" | "assistant", content: string }
  currentQuestion: null,
  sessionSummaryActive: false,
  questions: [],
  currentQuestionIndex: 0,
  challengeLevel: 'medium',
  questionType: 'multiple_choice',
  answerResults: {}, // { [questionIndex]: { question, isCorrect, chosenKey, correctKey } }
  askedQuestions: [], // Question stems already seen in this session
  nextChunkOffset: 0,
  initialSetupHtml: '',
};

const challengeGuidance = {
  easy: 'Ask for direct recall of one clearly stated fact, requiring one reasoning step.',
  medium: 'Ask the student to explain or compare related ideas explicitly covered in the material.',
  hard: [
    'Ask the student to connect multiple supported ideas or apply a principle taught in the material',
    'to a new scenario, requiring multiple reasoning steps.',
  ].join(' '),
};

async function submitToChatApi({
  message,
  userAction = '',
  pdfFile = null,
  pdfText = studySessionState.extractedPdfText,
  messageHistory = studySessionState.messageHistory,
  currentQuestion = studySessionState.currentQuestion,
  sessionSummary = null,
}) {
  const formData = new FormData();
  formData.append('message', message.trim());
  formData.append('assistant_action', userAction);
  formData.append('message_history', JSON.stringify(messageHistory));

  const isSessionSummary = userAction === 'session_summary';
  const hasQuestionSourceMaterial =
    !userAction && typeof currentQuestion?.source_material === 'string';
  const contextText = hasQuestionSourceMaterial ? currentQuestion.source_material : pdfText;

  if (isSessionSummary) {
    formData.append('session_summary', JSON.stringify(sessionSummary));
  }
  if (hasQuestionSourceMaterial) {
    if (contextText) {
      formData.append('file_text', contextText);
    }
  } else if (pdfFile instanceof File && pdfFile.size > 0) {
    formData.append('file', pdfFile);
  } else if (contextText) {
    formData.append('file_text', contextText);
  }

  if (currentQuestion && !userAction) {
    const questionForChat = { ...currentQuestion };
    delete questionForChat.source_material;
    formData.append('current_question', JSON.stringify(questionForChat));
  }

  const response = await fetch('/api/chat', {
    method: 'POST',
    body: formData,
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(data.error || `Request failed with status ${response.status}`);
  }

  if (data.extracted_file_text && !hasQuestionSourceMaterial) {
    studySessionState.extractedPdfText = data.extracted_file_text;
  }

  return data;
}

async function submitToQuestionApi({
  questionType,
  challengeLevel = studySessionState.challengeLevel,
  pdfFile = null,
  pdfText = studySessionState.extractedPdfText,
  previousQuestions = studySessionState.askedQuestions,
  chunkOffset = studySessionState.nextChunkOffset,
}) {
  const formData = new FormData();
  formData.append('question_type', questionType);
  formData.append('challenge_level', challengeLevel);
  formData.append('chunk_offset', String(chunkOffset));

  if (previousQuestions.length > 0) {
    formData.append('previous_questions', JSON.stringify(previousQuestions));
  }

  if (pdfFile instanceof File && pdfFile.size > 0) {
    formData.append('file', pdfFile);
  } else if (pdfText) {
    formData.append('file_text', pdfText);
  }

  const response = await fetch('/api/generate_questions', {
    method: 'POST',
    body: formData,
  });
  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(data.error || `Request failed with status ${response.status}`);
  }

  if (data.extracted_file_text) {
    studySessionState.extractedPdfText = data.extracted_file_text;
  }

  return data;
}

async function submitEssayEvaluation(question, studentAnswer) {
  const formData = new FormData();
  const questionForEvaluation = { ...question };
  delete questionForEvaluation.source_material;
  formData.append('question', JSON.stringify(questionForEvaluation));
  formData.append('student_answer', studentAnswer);
  formData.append('source_material', question.source_material || '');

  const response = await fetch('/api/evaluate_essay', {
    method: 'POST',
    body: formData,
  });
  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    const error = new Error(data.error || `Request failed with status ${response.status}`);
    error.status = response.status;
    throw error;
  }

  return data;
}

function setFormLoading(form, isLoading) {
  const submitBtn = form.querySelector('[data-submit-btn]');
  const spinner = form.querySelector('[data-submit-spinner]');
  const loadingMessage = form.querySelector('[data-submit-loading-message]');

  if (submitBtn) {
    submitBtn.disabled = isLoading;
    submitBtn.classList.toggle('opacity-60', isLoading);
    submitBtn.classList.toggle('cursor-not-allowed', isLoading);
  }
  if (spinner) {
    spinner.classList.toggle('hidden', !isLoading);
  }
  if (loadingMessage) {
    loadingMessage.classList.toggle('hidden', !isLoading);
  }
}

function setFormError(form, errorMessage = '') {
  const errorBox = form.querySelector('[data-form-error]');
  if (!errorBox) return;

  errorBox.textContent = errorMessage;
  errorBox.classList.toggle('hidden', !errorMessage);
}

function startQuestionBatch(data) {
  studySessionState.questions = data.reply;
  studySessionState.currentQuestion = data.reply[0] || null;
  studySessionState.sessionSummaryActive = false;
  studySessionState.currentQuestionIndex = 0;
  studySessionState.answerResults = {};
  studySessionState.messageHistory = [];

  if (typeof data.next_chunk_offset === 'number') {
    studySessionState.nextChunkOffset = data.next_chunk_offset;
  }

  const newStems = data.reply
    .map((q) => q?.question)
    .filter((stem) => typeof stem === 'string' && stem.trim());
  studySessionState.askedQuestions.push(...newStems);

  renderGeneratedQuestion(data.html);
}

async function handleSetupFormSubmit(event) {
  event.preventDefault();
  const form = event.currentTarget;
  setFormError(form, '');

  const fileInput = form.querySelector('[data-pdf-input]');
  const pdfFile = fileInput?.files?.[0] || null;
  const format = form.querySelector('input[name="format"]:checked')?.value || 'multiple_choice';
  const challengeLevel = form.querySelector('select[name="challenge_level"]')?.value || 'medium';

  if (!pdfFile && !studySessionState.extractedPdfText) {
    setFormError(form, 'Please upload a PDF or PowerPoint file before continuing.');
    return;
  }

  studySessionState.challengeLevel = challengeLevel;
  studySessionState.askedQuestions = [];
  studySessionState.nextChunkOffset = 0;

  setFormLoading(form, true);

  try {
    studySessionState.questionType = format;
    const data = ['multiple_choice', 'true_false', 'short_essay', 'mixed'].includes(format)
      ? await submitToQuestionApi({
          questionType: format,
          challengeLevel,
          pdfFile,
          previousQuestions: [],
          chunkOffset: 0,
        })
      : await submitToChatApi({
          message: [
            `Generate a ${format.replace('_', ' ')} practice question at the ${challengeLevel} challenge level`,
            'based on the uploaded study material.',
            challengeGuidance[challengeLevel],
            'Keep the question clear, use only information supported by the material, and do not make it challenging through trick wording.',
            'If the material cannot support this level, create a simpler supported question.',
          ].join(' '),
          pdfFile,
          userAction: '',
        });

    if (data.html) {
      startQuestionBatch(data);
    } else {
      appendChatBubble('assistant', String(data.reply));
    }
  } catch (error) {
    setFormError(form, error.message);
  } finally {
    setFormLoading(form, false);
  }
}

async function handleAssistantChatSubmit(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const textarea = form.querySelector('textarea[name="message"]');
  const userMessage = textarea?.value.trim() || '';

  if (!userMessage) return;

  await sendAssistantChatMessage(userMessage, form, textarea);
}

async function sendAssistantChatMessage(userMessage, form, textarea, clearInput = true) {
  setFormError(form, '');
  appendChatBubble('user', userMessage);
  if (clearInput) {
    textarea.value = '';
  }
  setFormLoading(form, true);

  try {
    const userAction = studySessionState.sessionSummaryActive
      ? 'session_summary'
      : studySessionState.currentQuestion
        ? ''
        : 'setup_assistant';
    const setupPdfFile =
      userAction === 'setup_assistant'
        ? document.querySelector('[data-setup-form] [data-pdf-input]')?.files?.[0] || null
        : null;
    const data = await submitToChatApi({
      message: userMessage,
      userAction,
      pdfFile: setupPdfFile,
      sessionSummary: studySessionState.sessionSummaryActive
        ? studySessionState.questions
            .map((question, index) => {
              const result = studySessionState.answerResults[index];
              return result
                ? { question: question.question, is_correct: result.isCorrect }
                : null;
            })
            .filter(Boolean)
        : null,
    });

    const replyText =
      typeof data.reply === 'string' ? data.reply : JSON.stringify(data.reply, null, 2);

    studySessionState.messageHistory.push(
      { role: 'user', content: userMessage },
      { role: 'assistant', content: replyText },
    );

    appendChatBubble('assistant', replyText);
    return true;
  } catch (error) {
    setFormError(form, error.message);
    return false;
  } finally {
    setFormLoading(form, false);
  }
}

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

// Subtitle and input placeholder for the assistant panel in each phase.
const CHAT_PHASES = {
  setup: {
    subtitle: 'Get help with setting up your session.',
    placeholder: 'For example, which question format should I choose?',
  },
  question: {
    subtitle: 'Get help with the current question.',
    placeholder: 'For example, can you give me a hint?',
  },
  summary: {
    subtitle: 'Get help with reviewing your results.',
    placeholder: 'For example, which topics should I review?',
  },
};

function resetChatForQuestion(
  message = 'Ask me for a hint or an explanation about this question.',
  phase = CHAT_PHASES.question,
) {
  const chatInput = document.getElementById('chat-input');
  if (chatInput) chatInput.placeholder = phase.placeholder;

  const container = document.getElementById('chat-container');
  if (!container) return;

  // The subtitle is the first item in the chat log, so rebuild it after
  // clearing the log (same markup as setup_assistant_chat.html).
  const subtitleRow = document.createElement('div');
  subtitleRow.className = 'flex justify-center mb-2';
  const subtitle = document.createElement('p');
  subtitle.dataset.chatSubtitle = '';
  subtitle.className = 'text-xs text-gray-500 font-medium';
  subtitle.textContent = phase.subtitle;
  subtitleRow.appendChild(subtitle);

  container.replaceChildren(subtitleRow);
  appendChatBubble('assistant', message);
}

function renderGeneratedQuestion(htmlString) {
  const target = document.getElementById('setup-form-container');
  if (!target || !htmlString) return;

  target.innerHTML = htmlString;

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

  // Each question gets a fresh chat: earlier messages (and the history sent
  // to the tutor) belong to a different question.
  studySessionState.messageHistory = [];
  resetChatForQuestion();
}

function returnToBeginning() {
  const target = document.getElementById('setup-form-container');
  if (!target || !studySessionState.initialSetupHtml) {
    window.location.reload();
    return;
  }

  studySessionState.extractedPdfText = '';
  studySessionState.messageHistory = [];
  studySessionState.currentQuestion = null;
  studySessionState.sessionSummaryActive = false;
  studySessionState.questions = [];
  studySessionState.currentQuestionIndex = 0;
  studySessionState.answerResults = {};
  studySessionState.askedQuestions = [];
  studySessionState.nextChunkOffset = 0;

  target.innerHTML = studySessionState.initialSetupHtml;

  const setupForm = target.querySelector('[data-setup-form]');
  if (setupForm) {
    setupForm.addEventListener('submit', handleSetupFormSubmit);
  }
  if (typeof bindAllPdfDropzones === 'function') {
    bindAllPdfDropzones(target);
  }

  resetChatForQuestion(
    'Upload new study material whenever you are ready to practice.',
    CHAT_PHASES.setup,
  );
}

function renderQuizSummary() {
  const target = document.getElementById('setup-form-container');
  if (!target) return;

  const total = studySessionState.questions.length;
  const hasEssayQuestions = studySessionState.questions.some(
    (question) => question.type === 'short_essay',
  );
  const results = Object.values(studySessionState.answerResults);
  const wrongItems = results.filter((item) => !item.isCorrect);
  const correctCount = total - wrongItems.length;
  const wrongCount = wrongItems.length;

  const answerDetails = (item) => {
    if (item.question.type === 'short_essay') {
      const missingPoints = item.missing_points
        .map((point) => `<li>${escapeHtml(point)}</li>`)
        .join('');
      return `
        <p class="text-xs text-gray-700"><span class="font-semibold">Feedback:</span> ${escapeHtml(item.feedback)}</p>
        <p class="text-xs text-emerald-700 font-medium">
          Suggested answer: ${escapeHtml(item.question.expected_answer)}
        </p>
        ${
          missingPoints
            ? `<div class="text-xs text-amber-800"><p class="font-semibold">Review these points:</p><ul class="list-disc pl-5 mt-1">${missingPoints}</ul></div>`
            : ''
        }
      `;
    }

    const correctText =
      item.question.type === 'true_false'
        ? item.question.correct_answer
          ? 'True'
          : 'False'
        : `${item.correctKey}. ${item.question.options?.[item.correctKey] || ''}`;
    return `<p class="text-xs text-emerald-700 font-medium">Correct answer: ${escapeHtml(correctText)}</p>`;
  };

  let focusHtml = '';
  if (wrongCount === 0) {
    focusHtml = `
      <div class="rounded-xl border border-emerald-200 bg-emerald-50/60 p-4 text-sm text-emerald-900">
        <p class="font-bold">${
          hasEssayQuestions
            ? 'Great work — all your answers met expectations on the first submission.'
            : 'Great work — you answered every question correctly on the first try.'
        }</p>
        <p class="text-xs mt-1">Try generating a new set of questions or choosing a higher challenge level to test yourself further.</p>
      </div>
    `;
  } else {
    const missedListHtml = wrongItems
      .map((item) => {
        return `
          <li class="rounded-xl border border-gray-200 bg-white p-4 space-y-1.5">
            <p class="text-sm font-semibold text-gray-900">${escapeHtml(item.question.question)}</p>
            ${answerDetails(item)}
          </li>
        `;
      })
      .join('');

    focusHtml = `
      <div class="space-y-3">
        <div>
          <h3 class="text-sm font-semibold text-gray-900">What to focus on</h3>
          <p class="text-xs text-gray-500 mt-0.5">
            Review the concepts behind the ${
              wrongCount === 1 ? 'question' : 'questions'
            } that need attention:
          </p>
        </div>
        <ul class="space-y-2.5">${missedListHtml}</ul>
      </div>
    `;
  }

  studySessionState.currentQuestion = null;
  studySessionState.sessionSummaryActive = true;
  studySessionState.messageHistory = [];

  target.innerHTML = `
    <div class="space-y-6">
      <header>
        <span class="text-xs font-semibold uppercase tracking-wider text-gray-500">Set complete</span>
        <h2 class="text-2xl font-bold tracking-tight text-gray-900 mt-1">Practice summary</h2>
        <p class="text-sm text-gray-600 mt-1">
          ${
            hasEssayQuestions
              ? `You got <span class="font-semibold text-gray-900">${correctCount} of ${total}</span> correct or meeting expectations on your first try (${wrongCount} need review).`
              : `You got <span class="font-semibold text-gray-900">${correctCount} of ${total}</span> right on your first try (${wrongCount} wrong).`
          }
        </p>
      </header>

      <div class="grid grid-cols-2 gap-3">
        <div class="rounded-xl border border-gray-200 bg-gray-50 p-4">
          <p class="text-xs font-medium text-gray-500">${
            hasEssayQuestions ? 'Correct / Met expectations' : 'Correct'
          }</p>
          <p class="text-2xl font-bold text-emerald-700 mt-1">${correctCount}</p>
        </div>
        <div class="rounded-xl border border-gray-200 bg-gray-50 p-4">
          <p class="text-xs font-medium text-gray-500">${
            hasEssayQuestions ? 'Wrong / Needs review' : 'Wrong'
          }</p>
          <p class="text-2xl font-bold text-red-600 mt-1">${wrongCount}</p>
        </div>
      </div>

      ${focusHtml}

      <p data-summary-error role="alert" class="hidden text-xs font-medium text-red-600"></p>

      <div class="pt-4 border-t border-gray-100 flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          data-return-start-btn
          class="text-sm font-semibold text-gray-700 hover:text-gray-900 px-4 py-2.5 rounded-xl border border-gray-300 hover:bg-gray-50 transition-colors"
        >
          Return to beginning
        </button>

        <button
          type="button"
          data-generate-more-btn
          class="bg-gray-900 hover:bg-black text-white font-medium text-sm px-6 py-2.5 rounded-xl transition-colors shadow-sm"
        >
          Generate new questions
        </button>
      </div>
    </div>
  `;

  resetChatForQuestion(
    wrongCount > 0
      ? 'Ask me to explain which questions or themes would be most useful to review.'
      : 'Nice job on that set! Ask me if you need help on setting up a new session.',
    CHAT_PHASES.summary,
  );

  const returnBtn = target.querySelector('[data-return-start-btn]');
  const generateMoreBtn = target.querySelector('[data-generate-more-btn]');
  const summaryError = target.querySelector('[data-summary-error]');

  returnBtn?.addEventListener('click', returnToBeginning);

  generateMoreBtn?.addEventListener('click', async () => {
    generateMoreBtn.disabled = true;
    generateMoreBtn.textContent = 'Generating...';
    summaryError.textContent = '';
    summaryError.classList.add('hidden');

    try {
      const data = await submitToQuestionApi({
        questionType: studySessionState.questionType,
        challengeLevel: studySessionState.challengeLevel,
        previousQuestions: studySessionState.askedQuestions,
        chunkOffset: studySessionState.nextChunkOffset,
      });

      if (data.html) {
        startQuestionBatch(data);
      }
    } catch (error) {
      summaryError.textContent = error.message;
      summaryError.classList.remove('hidden');
      generateMoreBtn.disabled = false;
      generateMoreBtn.textContent = 'Generate new questions';
    }
  });
}

function initQuestionForm(form) {
  const submitBtn = form.querySelector('[data-submit-answer-btn]');
  const nextBtn = form.querySelector('[data-next-question-btn]');
  const retryBtn = form.querySelector('[data-retry-btn]');
  const revealBtn = form.querySelector('[data-reveal-btn]');
  const whyWrongBtn = form.querySelector('[data-why-wrong-btn]');
  const feedbackBox = form.querySelector('[data-answer-feedback]');
  const feedbackTitle = form.querySelector('[data-feedback-title]');
  const feedbackBody = form.querySelector('[data-feedback-body]');
  const incorrectActions = form.querySelector('[data-incorrect-actions]');
  const essayAnswer = form.querySelector('[data-essay-answer]');
  const essayLoading = form.querySelector('[data-essay-loading]');
  const essayError = form.querySelector('[data-essay-error]');
  const essaySubmitLabel = form.querySelector('[data-essay-submit-label]');
  const coveredPointsSection = form.querySelector('[data-covered-points-section]');
  const coveredPointsList = form.querySelector('[data-covered-points]');
  const missingPointsSection = form.querySelector('[data-missing-points-section]');
  const missingPointsList = form.querySelector('[data-missing-points]');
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
  async function submitShortEssay(question) {
    const studentAnswer = essayAnswer.value.trim();
    if (!studentAnswer) {
      essayAnswer.focus();
      return;
    }

    essayError.textContent = '';
    essayError.classList.add('hidden');
    submitBtn.disabled = true;
    submitBtn.classList.add('opacity-60', 'cursor-not-allowed');
    essayLoading.classList.remove('hidden');

    try {
      const evaluation = await submitEssayEvaluation(question, studentAnswer);
      const meetsExpectations = evaluation.assessment === 'meets_expectations';
      studySessionState.answerResults[questionIndex] = {
        question,
        isCorrect: meetsExpectations,
        assessment: evaluation.assessment,
        feedback: evaluation.feedback,
        covered_points: evaluation.covered_points,
        missing_points: evaluation.missing_points,
      };

      const assessmentTitles = {
        meets_expectations: 'Meets expectations',
        partially_correct: 'Partially correct',
        incorrect: 'Needs work',
      };
      feedbackBox.className = meetsExpectations
        ? 'rounded-xl border border-emerald-200 bg-emerald-50/60 p-4 text-sm text-emerald-900 space-y-3'
        : 'rounded-xl border border-amber-200 bg-amber-50/60 p-4 text-sm text-amber-950 space-y-3';
      feedbackTitle.textContent = assessmentTitles[evaluation.assessment];
      feedbackBody.textContent = evaluation.feedback;

      const renderPoints = (section, list, points) => {
        list.replaceChildren();
        section.classList.toggle('hidden', points.length === 0);
        for (const point of points) {
          const item = document.createElement('li');
          item.textContent = point;
          list.appendChild(item);
        }
      };
      renderPoints(coveredPointsSection, coveredPointsList, evaluation.covered_points);
      renderPoints(missingPointsSection, missingPointsList, evaluation.missing_points);

      feedbackBox.classList.remove('hidden');
      essayAnswer.disabled = true;
      submitBtn.classList.add('hidden');
      nextBtn.classList.remove('hidden');
    } catch (error) {
      essayError.textContent =
        error.status === 429
          ? 'The AI per-minute response limit has been reached. This may take a little while; your answer is still here. Please submit it again shortly.'
          : error.message;
      essayError.classList.remove('hidden');
      if (error.status === 429) {
        essaySubmitLabel.textContent = 'Retry evaluation';
      }
    } finally {
      essayLoading.classList.add('hidden');
      submitBtn.disabled = false;
      submitBtn.classList.remove('opacity-60', 'cursor-not-allowed');
    }
  }

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    const question = studySessionState.questions[questionIndex];
    if (question?.type === 'short_essay') {
      void submitShortEssay(question);
      return;
    }

    const selectedInput = form.querySelector('input[name="selected_option"]:checked');
    const correctAnswer = question?.correct_answer;
    const isTrueFalse = question?.type === 'true_false';
    const correctKey = isTrueFalse ? String(correctAnswer) : correctAnswer;

    if (
      !selectedInput ||
      (isTrueFalse ? typeof correctAnswer !== 'boolean' : typeof correctAnswer !== 'string')
    ) {
      return;
    }
    studySessionState.currentQuestion = question;

    const chosenKey = isTrueFalse ? selectedInput.value === 'true' : selectedInput.value;
    const isCorrect = chosenKey === correctAnswer;

    // Record first-attempt result for the end-of-set summary
    if (!(questionIndex in studySessionState.answerResults)) {
      studySessionState.answerResults[questionIndex] = {
        question,
        isCorrect,
        chosenKey,
        correctKey,
      };
    }

    resetCards();
    setInputsDisabled(true);
    submitBtn.classList.add('hidden');
    nextBtn.classList.remove('hidden');
    feedbackBox.classList.remove('hidden');

    if (isCorrect) {
      markOptionCard(String(chosenKey), 'correct');
      feedbackBox.className =
        'rounded-xl border border-emerald-200 bg-emerald-50/60 p-4 text-sm text-emerald-900 space-y-2';
      feedbackTitle.textContent = 'Correct!';
      feedbackBody.textContent = 'Nice work — you selected the right answer.';
      incorrectActions.classList.add('hidden');
    } else {
      markOptionCard(String(chosenKey), 'incorrect');
      feedbackBox.className =
        'rounded-xl border border-red-200 bg-red-50/60 p-4 text-sm text-red-900 space-y-3';
      feedbackTitle.classList.toggle('hidden', isTrueFalse);
      feedbackTitle.textContent = isTrueFalse ? '' : 'Not quite';
      feedbackBody.textContent = isTrueFalse
        ? 'That answer is incorrect.'
        : 'That answer is incorrect. You can try again before revealing the answer.';
      incorrectActions.classList.remove('hidden');
    }
  });

  whyWrongBtn?.addEventListener('click', async () => {
    const selectedInput = form.querySelector('input[name="selected_option"]:checked');
    const chatForm = document.querySelector('[data-chat-form]');
    const chatTextarea = chatForm?.querySelector('textarea[name="message"]');
    if (
      !selectedInput ||
      !chatForm ||
      !chatTextarea ||
      chatForm.querySelector('[data-submit-btn]')?.disabled
    ) {
      return;
    }

    const answer = selectedInput.value === 'true' ? 'True' : 'False';
    whyWrongBtn.disabled = true;
    const sent = await sendAssistantChatMessage(
      `I answered ${answer}, why is it wrong?`,
      chatForm,
      chatTextarea,
      false,
    );
    if (sent) {
      whyWrongBtn.classList.add('hidden');
    } else {
      whyWrongBtn.disabled = false;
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
    const correctAnswer = question?.correct_answer;
    const isTrueFalse = question?.type === 'true_false';
    if (isTrueFalse ? typeof correctAnswer !== 'boolean' : typeof correctAnswer !== 'string') {
      return;
    }

    studySessionState.currentQuestion = question;
    markOptionCard(String(correctAnswer), 'correct');
    incorrectActions.classList.add('hidden');
    feedbackBody.textContent = `The correct answer is ${
      isTrueFalse ? (correctAnswer ? 'True' : 'False') : correctAnswer
    }.`;
  });

  // 4. Advance to next question, or show the end-of-set summary
  nextBtn?.addEventListener('click', () => {
    if (questionIndex + 1 < studySessionState.questions.length) {
      showQuestion(questionIndex + 1);
      return;
    }

    renderQuizSummary();
  });
}

function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

document.addEventListener('DOMContentLoaded', () => {
  const setupContainer = document.getElementById('setup-form-container');
  if (setupContainer) {
    studySessionState.initialSetupHtml = setupContainer.innerHTML;
  }

  const setupForm = document.querySelector('[data-setup-form]');
  if (setupForm) {
    setupForm.addEventListener('submit', handleSetupFormSubmit);
  }

  const chatForm = document.querySelector('[data-chat-form]');
  if (chatForm) {
    chatForm.addEventListener('submit', handleAssistantChatSubmit);

    const chatTextarea = chatForm.querySelector('textarea[name="message"]');
    chatTextarea?.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
      event.preventDefault();
      if (chatForm.querySelector('[data-submit-btn]')?.disabled) return;
      chatForm.requestSubmit();
    });
  }
});
