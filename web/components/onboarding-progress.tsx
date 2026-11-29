import { ONBOARDING_STEPS } from "@/lib/onboarding";

export function OnboardingProgress({ step }: { step: number }) {
  return <ol className="onboarding-steps" aria-label="Signup progress">
    {ONBOARDING_STEPS.map((label, index) => <li key={label} aria-label={label} aria-current={index === step ? "step" : undefined} data-complete={index < step}>
      <span className="onboarding-step-number" aria-hidden="true">{index < step ? "✓" : index + 1}</span>
      <span className="onboarding-step-label">{label}</span>
    </li>)}
  </ol>;
}
