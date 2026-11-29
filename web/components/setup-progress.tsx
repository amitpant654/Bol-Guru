export function SetupProgress({ step }: { step: number }) {
  return <ol className="setup-progress" aria-label="Account setup">
    {["Account", "Consent", "Learner", "Ready"].map((name, i) => <li key={name} aria-current={step === i ? "step" : undefined}><span aria-hidden="true">{i < step ? "✓" : i + 1}</span>{name}</li>)}
  </ol>;
}
