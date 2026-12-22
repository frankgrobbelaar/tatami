/** Tatami's mark for now: the mats of a four-and-a-half-mat room, four turning round a half mat.
 * Its own mark comes with Tatami's look, from the design canvas. */
export function TatamiLogo({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      <rect x="1" y="1" width="22" height="22" rx="7" className="fill-accent" />
      <rect x="5.4" y="5.4" width="8.53" height="3.87" rx="0.9" className="fill-on-accent" />
      <rect x="14.73" y="5.4" width="3.87" height="8.53" rx="0.9" className="fill-on-accent" />
      <rect x="10.07" y="14.73" width="8.53" height="3.87" rx="0.9" className="fill-on-accent" />
      <rect x="5.4" y="10.07" width="3.87" height="8.53" rx="0.9" className="fill-on-accent" />
      <rect x="10.07" y="10.07" width="3.87" height="3.87" rx="0.9" className="fill-on-accent" />
    </svg>
  );
}
