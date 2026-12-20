export function Mark() {
  return (
    <svg viewBox="0 0 44 44" aria-hidden="true">
      <path fill="#126542" d="M1 15q0-4 4-3l13 5q4 2 4 6v18L4 34q-3-1-3-5Z" />
      <path fill="#21a66a" d="M43 15q0-4-4-3l-13 5q-4 2-4 6v18l18-7q3-1 3-5Z" />
      <path
        fill="#7ecf62"
        stroke="white"
        strokeWidth="2"
        d="M22 36C18 25 8 24 8 14V3c11 4 14 10 14 17Z"
      />
      <circle cx="30" cy="7" r="5" fill="#ffb83e" />
    </svg>
  );
}

export function FolderArt() {
  return (
    <svg
      className="folderArt"
      aria-hidden="true"
      viewBox="0 0 128 86"
      fill="none"
      stroke="#6576be"
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeWidth="1.7"
    >
      <ellipse cx="64" cy="76" rx="48" ry="4" stroke="none" fill="#eaedfa" />
      <path fill="#aebdf8" d="M26 67 21 23q-1-6 5-6h22l9 9h40q6 0 6 5l-4 39Z" />
      <g transform="rotate(-6 60 40)">
        <rect x="35" y="14" width="53" height="48" rx="5" fill="white" />
        <path d="M44 23h25m-25 7h35" stroke="#b4bef0" strokeWidth="3" />
      </g>
      <path
        d="M26 69q-1-3 1-9l5-16q1-6 7-6h64q6 0 4 6l-7 25q-1 5-7 5H33q-6 0-7-5Z"
        fill="#dce4ff"
      />
      <path d="M57 49h17" strokeWidth="3" />
      <path stroke="#8999da" d="m11 43 4 1m-2-12 4 3m94-8 3-4m-1 11 6-1" />
      <path
        fill="#ffc857"
        stroke="#edac38"
        d="M99 5q0 8 7 9-7 1-7 8-1-7-7-8 6-1 7-9Z"
      />
    </svg>
  );
}

export function SampleArt() {
  return (
    <svg viewBox="0 0 64 64" aria-hidden="true" className="sampleArt">
      <rect width="64" height="64" rx="16" fill="#fff6d8" />
      <circle cx="40" cy="23" r="12" fill="#ffc351" />
      <path d="M9 42q11 1 19-7t20-4q-7 1-7 7t13 6Q35 62 9 42" fill="#5bc9c9" />
      <path d="M10 45q10 6 25-1t20 2q-24 17-45-1" fill="#2786a4" />
      <path
        d="M13 23q4-1 7 3 1-5 6-6"
        fill="none"
        stroke="#195365"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
    </svg>
  );
}
