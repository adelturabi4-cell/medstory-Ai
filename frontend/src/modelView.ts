export type View = { angle: number; zoom: number; center: number; widthScale?: number }

const modelHeight = 1.9

export function fitModel(width: number, height: number, widthScale = 1) {
  return Math.min(height / modelHeight, width / (.85 * widthScale))
}

export function pan(view: View, offset: number): View {
  const limit = modelHeight / 2
  return { ...view, center: Math.max(-limit, Math.min(limit, view.center + offset)) }
}
