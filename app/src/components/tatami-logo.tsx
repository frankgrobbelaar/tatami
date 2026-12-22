/** Tatami's mark: a four-and-a-half-mat room seen from above, four mats turning round the half mat
 * at its centre, stamped in the theme's accent like a seal. In the window it takes the theme's
 * colours, as the design canvas draws it; the app's icon (app/src-tauri/icons/tatami.svg) is Sumi's,
 * the default theme's, on a tile of its own. Drawn bigger (Settings › About's, 40 px), its lines
 * are finer, as the canvas draws them. */
export function TatamiLogo({ size = 18 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <g className="stroke-fg" strokeWidth={size > 24 ? 1.4 : 1.7}>
        <rect x="2" y="2" width="20" height="20" rx="3" />
        <path d="M2 8.67H15.33M15.33 2V15.33M8.67 15.33H22M8.67 8.67V22" />
      </g>
      <rect x="8.67" y="8.67" width="6.66" height="6.66" className="fill-accent" />
    </svg>
  );
}
