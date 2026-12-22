export type Lane = 'local' | 'external'
/** `out`: the arrow from the local lane into this card. `back`: the arrow from the card on the right into this one. */
export type Arrow = 'out' | 'back' | null

/** Grid row per step: the external call sits beside the step that fed it, everything else goes one further down. */
export function laneRows(lanes: Lane[]): { row: number; arrow: Arrow; answered: boolean }[] {
  let row = 0
  return lanes.map((lane, i) => {
    const before = lanes[i - 1]
    const beside = lane === 'external' && before === 'local'
    if (!beside) row += 1
    return { row, arrow: beside ? 'out' : lane === 'local' && before === 'external' ? 'back' : null, answered: lanes[i + 1] === 'local' }
  })
}
