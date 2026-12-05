// Small, purposeful transitions only: content entering, drawers sliding.
export const fadeUp = {
  initial: { opacity: 0, y: 6 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.18, ease: 'easeOut' as const } },
  exit: { opacity: 0, y: 4, transition: { duration: 0.12 } },
}

export const drawer = {
  initial: { x: 24, opacity: 0 },
  animate: { x: 0, opacity: 1, transition: { duration: 0.2, ease: 'easeOut' as const } },
  exit: { x: 24, opacity: 0, transition: { duration: 0.15 } },
}
