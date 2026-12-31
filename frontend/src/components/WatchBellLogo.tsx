export function WatchBellLogo({
  size = 32,
  showWordmark = true,
  className = "",
}: {
  size?: number;
  showWordmark?: boolean;
  className?: string;
}) {
  return (
    <span className={`inline-flex items-center gap-2.5 select-none ${className}`}>
      <svg
        width={size}
        height={size}
        viewBox="0 0 64 64"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="shrink-0 drop-shadow-[0_4px_12px_rgba(26,115,232,0.28)]"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id="wbl-bg" x1="6" y1="4" x2="58" y2="60" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#3B82F6" />
            <stop offset="55%" stopColor="#1A73E8" />
            <stop offset="100%" stopColor="#174EA6" />
          </linearGradient>
          <linearGradient id="wbl-bell" x1="22" y1="16" x2="42" y2="46" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="100%" stopColor="#D2E3FC" />
          </linearGradient>
        </defs>
        <path
          d="M32 2C50.4 2 62 13.6 62 32C62 50.4 50.4 62 32 62C13.6 62 2 50.4 2 32C2 13.6 13.6 2 32 2Z"
          fill="url(#wbl-bg)"
        />
        <path
          d="M32 3.2C49.7 3.2 60.8 14.3 60.8 32C60.8 49.7 49.7 60.8 32 60.8C14.3 60.8 3.2 49.7 3.2 32C3.2 14.3 14.3 3.2 32 3.2Z"
          stroke="#FFFFFF"
          strokeOpacity="0.22"
          strokeWidth="1.5"
        />
        <path
          d="M44.5 14.5C47.8 16.5 50 19.8 50.6 23.6"
          stroke="#C2E7FF"
          strokeOpacity="0.72"
          strokeWidth="2.4"
          strokeLinecap="round"
        />
        <path
          d="M19.5 14.5C16.2 16.5 14 19.8 13.4 23.6"
          stroke="#C2E7FF"
          strokeOpacity="0.45"
          strokeWidth="2.4"
          strokeLinecap="round"
        />
        <path
          d="M32 15.5C24.8 15.5 19.5 21 19.5 28.4V35.2L15.4 40.8C14.6 41.9 15.4 43.5 16.8 43.5H47.2C48.6 43.5 49.4 41.9 48.6 40.8L44.5 35.2V28.4C44.5 21 39.2 15.5 32 15.5Z"
          fill="url(#wbl-bell)"
        />
        <path
          d="M27.3 46.2C28.1 48.7 29.9 50.2 32 50.2C34.1 50.2 35.9 48.7 36.7 46.2H27.3Z"
          fill="#D2E3FC"
        />
        <circle cx="46.5" cy="17.5" r="5.5" fill="#81C995" stroke="#1A73E8" strokeWidth="2.5" />
      </svg>
      {showWordmark && (
        <span className="text-[18px] font-semibold tracking-[-0.02em] text-[#e3e3e3]">
          Watch<span className="text-[#a8c7fa]">Bell</span>
        </span>
      )}
    </span>
  );
}
