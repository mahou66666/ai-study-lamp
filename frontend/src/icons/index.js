import { h } from 'vue'

const createIcon = (pathData, size = 20) => ({
  props: {
    size: { type: Number, default: size },
    color: { type: String, default: 'currentColor' },
  },
  setup(props) {
    return () =>
      h(
        'svg',
        {
          width: props.size,
          height: props.size,
          viewBox: '0 0 24 24',
          fill: 'none',
          stroke: props.color,
          'stroke-width': 2,
          'stroke-linecap': 'round',
          'stroke-linejoin': 'round',
          'aria-label': 'icon',
        },
        [h('path', { d: pathData })]
      )
  },
})

export const IconPlay = createIcon('M5 3l14 9-14 9V3z', 20)
export const IconPause = createIcon('M6 4h4v16H6V4zm8 0h4v16h-4V4z', 20)
export const IconMessage = createIcon('M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z', 20)
export const IconChart = createIcon('M18 20V10M12 20V4M6 20v-6', 20)
export const IconBulb = createIcon('M9 18h6M10 22h4M14 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 14 2z', 20)
export const IconMic = createIcon('M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3zM19 10v2a7 7 0 0 1-14 0v-2M12 19v4M8 23h8', 20)
export const IconSend = createIcon('M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z', 20)
export const IconClock = createIcon('M12 6v6l4 2M12 22a10 10 0 1 1 0-20 10 10 0 0 1 0 20z', 20)
export const IconCheck = createIcon('M5 13l4 4L19 7', 16)
export const IconX = createIcon('M18 6L6 18M6 6l12 12', 16)
export const IconSun = createIcon('M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41M12 6a6 6 0 1 0 0 12 6 6 0 0 0 0-12z', 20)
export const IconUser = createIcon('M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z', 20)