/** Fog Mode mark: a wave-blue disc (Hokusai) with fog bands drifting across it (Friedrich). */
export function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect width="32" height="32" rx="8" fill="#213A51" />
      <circle cx="16" cy="15" r="7.5" fill="#F3EEE2" />
      <path d="M5 17.5h13M9 21h18M4 24.5h11" stroke="#C9CED8" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  );
}
