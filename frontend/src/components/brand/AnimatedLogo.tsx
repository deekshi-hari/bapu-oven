import { useEffect, useState, type CSSProperties } from 'react'

import base from '../../assets/brand/logo-anim/base.webp'
import fire from '../../assets/brand/logo-anim/fire.webp'
import letterA from '../../assets/brand/logo-anim/letter-A.webp'
import apostrophe from '../../assets/brand/logo-anim/letter-apostrophe.webp'
import letterB from '../../assets/brand/logo-anim/letter-B.webp'
import letterP from '../../assets/brand/logo-anim/letter-P.webp'
import letterS from '../../assets/brand/logo-anim/letter-S.webp'
import letterU from '../../assets/brand/logo-anim/letter-U.webp'
import oven from '../../assets/brand/logo-anim/oven.webp'
import './animatedLogo.css'

/** The letters of BAPU'S in falling order, each with its centre (for the tilt). */
const LETTERS = [
  { src: letterB, centre: '16.5% 65.7%' },
  { src: letterA, centre: '36.4% 65.2%' },
  { src: letterP, centre: '51.1% 62.2%' },
  { src: letterU, centre: '66.8% 63.6%' },
  { src: apostrophe, centre: '77.6% 54.2%' },
  { src: letterS, centre: '85.5% 66.9%' },
]

/** Where the moving flames, the glow and the sparks sit on the logo (percent of its size). */
const FIRE_BOX: CSSProperties = { left: '37.57%', top: '22.626%', width: '25.227%', height: '17.273%' }
const GLOW_BOX: CSSProperties = { left: '33%', top: '14%', width: '34%', height: '34%' }
const SPARKS_BOX: CSSProperties = { left: '41%', top: '20%', width: '18%', height: '13%' }
const SPARKS = [
  { left: '30%', delay: '0s', drift: '-60%' },
  { left: '52%', delay: '0.7s', drift: '40%' },
  { left: '64%', delay: '1.3s', drift: '-30%' },
  { left: '42%', delay: '1.8s', drift: '70%' },
]

const ALL_IMAGES = [base, oven, fire, ...LETTERS.map((l) => l.src)]
/** If an image is very slow, start anyway after this long. */
const START_ANYWAY_MS = 3000

/**
 * Bapu's Oven logo, animated: on a plain background the letters of BAPU'S fall
 * in one by one; then the rest of the badge appears and the oven rises with a
 * moving fire. Plays once per page load;
 * the fire keeps moving. Layers are made from the original logo (scripts in the
 * frontend README). Screen readers get one image with the logo's description.
 */
export default function AnimatedLogo({ label, className = '' }: { label: string; className?: string }) {
  const [playing, setPlaying] = useState(false)

  useEffect(() => {
    let cancelled = false
    const start = () => !cancelled && setPlaying(true)
    const timer = window.setTimeout(start, START_ANYWAY_MS)
    Promise.all(
      ALL_IMAGES.map((src) => {
        const img = new Image()
        img.src = src
        return img.decode().catch(() => undefined)
      }),
    ).then(start)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [])

  return (
    <div role="img" aria-label={label} className={`logo-anim select-none ${playing ? 'is-playing' : ''} ${className}`}>
      <img src={base} alt="" draggable={false} className="logo-layer logo-base" />

      <div className="logo-layer logo-oven">
        <img src={oven} alt="" draggable={false} className="logo-layer" />
        <div className="logo-fire" style={{ ...FIRE_BOX, backgroundImage: `url(${fire})` }} />
        <div className="logo-glow" style={GLOW_BOX} />
        <div className="logo-sparks" style={SPARKS_BOX}>
          {SPARKS.map((spark) => (
            <span
              key={spark.left}
              className="logo-spark"
              style={{ left: spark.left, animationDelay: spark.delay, '--drift': spark.drift } as CSSProperties}
            />
          ))}
        </div>
      </div>

      {LETTERS.map(({ src, centre }, i) => (
        <img
          key={src}
          src={src}
          alt=""
          draggable={false}
          className="logo-layer logo-letter"
          style={{ '--i': i, transformOrigin: centre } as CSSProperties}
        />
      ))}
    </div>
  )
}
