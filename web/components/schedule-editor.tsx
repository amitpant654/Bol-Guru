"use client";

import { useState } from "react";
import { WEEKDAYS, type Slot, type Subject } from "@/lib/api";

export function ScheduleEditor({
  initial,
  subjects,
  timezone,
  onSave,
  value,
  onChange,
  saveLabel = "Save schedule",
}: {
  initial: Slot[];
  subjects: Subject[];
  timezone: string;
  onSave: (slots: Slot[]) => Promise<void>;
  value?: Slot[];
  onChange?: (slots: Slot[]) => void;
  saveLabel?: string;
}) {
  const [localSlots, setLocalSlots] = useState<Slot[]>(initial.map((s) => ({ ...s, start: s.start.slice(0, 5) })));
  const slots = (value ?? localSlots).map((slot) => ({ ...slot, start: slot.start.slice(0, 5) }));
  function setSlots(next: Slot[]) { setLocalSlots(next); onChange?.(next); }
  const update = (i: number, patch: Partial<Slot>) => setSlots(slots.map((s, j) => (j === i ? { ...s, ...patch } : s)));

  return (
    <section aria-labelledby="schedule-h">
      <h2 id="schedule-h">Weekly schedule</h2>
      <p className="note">Times are in {timezone}.</p>
      {slots.some((slot) => !subjects.includes(slot.subject)) && <p role="alert" className="error">A session uses a subject you removed. Choose a selected subject or remove that session.</p>}
      {slots.length === 0 && <p>No sessions scheduled.</p>}
      <ul className="slots">
        {slots.map((s, i) => (
          <li key={i} className="slot">
            <label>
              Day
              <select value={s.weekday} onChange={(e) => update(i, { weekday: Number(e.target.value) })}>
                {WEEKDAYS.map((d, n) => (
                  <option key={d} value={n}>
                    {d}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Start
              <input type="time" value={s.start} onInput={(e) => update(i, { start: e.currentTarget.value })} onChange={(e) => update(i, { start: e.target.value })} required />
            </label>
            <label>
              Minutes
              <input
                type="number"
                min={5}
                max={120}
                value={s.duration_min}
                onChange={(e) => update(i, { duration_min: Number(e.target.value) })}
              />
            </label>
            <label>
              Subject
              <select value={s.subject} onChange={(e) => update(i, { subject: e.target.value as Subject })}>
                {!subjects.includes(s.subject) && <option value={s.subject}>{s.subject} — no longer selected</option>}
                {subjects.map((x) => (
                  <option key={x} value={x}>
                    {x}
                  </option>
                ))}
              </select>
            </label>
            <button type="button" className="secondary" onClick={() => setSlots(slots.filter((_, j) => j !== i))}>
              Remove
            </button>
          </li>
        ))}
      </ul>
      <div className="row-actions">
        <button
          type="button"
          className="secondary"
          disabled={subjects.length === 0 || slots.length >= 21}
          onClick={() => setSlots([...slots, { weekday: 0, start: "17:00", duration_min: 30, subject: subjects[0] }])}
        >
          Add session
        </button>
        <button type="button" onClick={() => onSave(slots.map((s) => ({ ...s, start: `${s.start}:00` })))}>
          {saveLabel}
        </button>
      </div>
    </section>
  );
}
