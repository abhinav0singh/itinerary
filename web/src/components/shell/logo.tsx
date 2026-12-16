/** Fog Mode mark: a headlight beam cutting through three fog bands. */
export function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <defs>
        <linearGradient id="fm-beam" x1="0" x2="1">
          <stop offset="0" stopColor="#E8AC72" stopOpacity="0.95" />
          <stop offset="1" stopColor="#E8AC72" stopOpacity="0" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="8" fill="#161C22" />
      <path d="M7 16 L28 9 L28 23 Z" fill="url(#fm-beam)" />
      <circle cx="7.5" cy="16" r="2.6" fill="#EAECE8" />
      <path d="M4 10.5h9M3 21.5h12M18 26h10" stroke="#B3C1CC" strokeOpacity="0.55" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}
