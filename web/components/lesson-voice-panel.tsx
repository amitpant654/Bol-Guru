"use client";

import { words } from "@/lib/journey";
import { VOICE_LABEL, VOICE_STATUS_TEXT, type VoiceState, type VoiceStatus } from "@/lib/voice";

export function LessonVoicePanel({ locale, available, active, busy, ended, offline, paused, state, status, error, hasLesson, resumable, onStart, onPause, onType, onHinglish, hinglish = false, assessment = false }: {
  locale: string;
  available: boolean | null;
  active: boolean;
  busy: boolean;
  ended: boolean;
  offline: boolean;
  paused: boolean;
  state: VoiceState;
  status: VoiceStatus | null;
  error: string | null;
  hasLesson: boolean;
  resumable: boolean;
  onStart: () => void;
  onPause: () => void;
  onType: () => void;
  onHinglish: () => void;
  hinglish?: boolean;
  assessment?: boolean;
}) {
  const t = (en: string, hi: string) => words(locale, en, hi);
  const hindiStates: Record<VoiceState, string> = {
    connecting: "आवाज़ जुड़ रही है…", listening: "आपकी बारी — बोलिए", hearing: "सुन रहे हैं…",
    thinking: "सोच रहे हैं…", speaking: "शिक्षक बोल रहे हैं…", paused: "विराम", ended: "आवाज़ बंद है",
  };
  const label = active ? words(locale, VOICE_LABEL[state], hindiStates[state])
    : busy ? t("Getting ready…", "तैयारी हो रही है…")
    : available === null ? t("Checking microphone availability…", "आवाज़ की उपलब्धता जाँची जा रही है…")
    : available ? t("Learn by talking", "बोलकर सीखें") : t("Keep learning by typing", "लिखकर सीखना जारी रखें");
  return (
    <section className="voice-workspace" aria-label={t("Voice tutor", "बोलकर सिखाने वाले शिक्षक")} data-voice-state={active ? state : "ready"}>
      <div className="voice-workspace-main">
        <button type="button" className={`microphone-button${active ? " is-active" : ""}`} disabled={busy || ended || offline || !available}
          aria-label={active ? (paused ? t("Resume microphone", "माइक्रोफ़ोन जारी करें") : t("Pause microphone", "माइक्रोफ़ोन रोकें")) : t("Start voice lesson", "बोलकर पाठ शुरू करें")}
          onClick={active ? onPause : onStart}>
          <span className="microphone-icon" aria-hidden="true"><span /></span>
        </button>
        <div className="voice-workspace-copy">
          <p className="voice-workspace-label">{t("Your voice tutor", "बोलकर सीखने का साथी")}</p>
          <h2 role="status" aria-live="polite">{ended ? t("Your place is saved", "आपकी जगह सुरक्षित है") : label}</h2>
          <p>{active ? t("Say your answer, ask a question, or ask for a hint. Pause listening when you want to type.", "उत्तर बोलें, सवाल पूछें या संकेत माँगें। लिखने के लिए सुनना रोकें।")
            : available === null ? t("Preparing your tutor. You can also use typing.", "शिक्षक की तैयारी हो रही है। आप लिख भी सकते हैं।")
            : available ? t("Talk through the lesson with your tutor. Allow microphone access when you start.", "शिक्षक के साथ बात करके सीखें। शुरू करते समय माइक्रोफ़ोन की अनुमति दें।")
            : t("Voice is currently unavailable. Your lesson and typed answers are still available.", "अभी आवाज़ उपलब्ध नहीं है। आप पाठ पढ़कर और उत्तर लिखकर आगे बढ़ सकते हैं।")}</p>
        </div>
      </div>
      {hinglish && <p className="hinglish-note" role="status">{t("Explaining in everyday Hindi with English technical terms. Choose English or हिन्दी above to switch back.", "अब आसान English + Hindi में समझाएँगे। वापस बदलने के लिए ऊपर English या हिन्दी चुनें।")}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {active && status && <p role="status">{words(locale, VOICE_STATUS_TEXT[status], status === "lost" ? "आवाज़ का संपर्क टूट गया। लिखकर जारी रखें या फिर जुड़ें।" : status === "silence_paused" ? "शांति के कारण विराम है। तैयार होने पर जारी करें।" : "आवाज़ का संपर्क बहाल किया जा रहा है।")}</p>}
      <div className="voice-workspace-actions">
        {!active && available && !ended && <button type="button" disabled={busy || offline} onClick={onStart}>
          {hasLesson || resumable ? t("Continue by voice", "बोलकर जारी रखें") : t("Start voice lesson", "बोलकर पाठ शुरू करें")}
        </button>}
        {(active || hasLesson) && <button type="button" className="secondary" disabled={!active || busy || ended || offline} onClick={onPause}>
          {paused ? t("Resume Listening", "फिर सुनें") : t("Pause Listening", "सुनना रोकें")}
        </button>}
        {(active || hasLesson) && <button type="button" className="secondary" disabled={!available || busy || ended || offline || assessment}
          aria-pressed={hinglish} onClick={onHinglish}>
          Explain in Hinglish (English + Hindi)
        </button>}
        {!ended && ((!active && !hasLesson) || status === "lost") && <button type="button" className="secondary" disabled={busy || offline} onClick={onType}>
          {t("Use typing", "लिखकर सीखें")}
        </button>}
      </div>
    </section>
  );
}
