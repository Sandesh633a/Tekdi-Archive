import { useEffect, useRef, useState } from 'react'
import { PauseIcon, PlayIcon } from './Icons.jsx'

/**
 * Full-bleed editorial ambient video hero with warm scrim, Play/Pause control,
 * automatic reduced-motion respect, and graceful static poster fallback.
 */
export default function AmbientVideoHero({
  videoSrc,
  posterSrc,
  alt = '',
  label = 'Ambient loop',
  className = '',
  contentClassName = '',
  scrim = 'archive',
  children,
}) {
  const videoRef = useRef(null)
  const [failed, setFailed] = useState(false)
  const [isPlaying, setIsPlaying] = useState(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return true
    return !window.matchMedia('(prefers-reduced-motion: reduce)').matches
  })

  useEffect(() => {
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    if (!mq) return
    const handleChange = (e) => {
      if (e.matches) {
        setIsPlaying(false)
        videoRef.current?.pause()
      }
    }
    mq.addEventListener?.('change', handleChange)
    return () => mq.removeEventListener?.('change', handleChange)
  }, [])

  useEffect(() => {
    const el = videoRef.current
    if (!el || failed || !videoSrc) return
    if (isPlaying) {
      const p = el.play()
      if (p && typeof p.catch === 'function') {
        p.catch(() => setIsPlaying(false))
      }
    } else {
      el.pause()
    }
  }, [isPlaying, failed, videoSrc])

  const scrimClass =
    scrim === 'bottom'
      ? 'bg-gradient-to-t from-ink/90 via-ink/50 to-ink/20'
      : scrim === 'forest'
      ? 'bg-gradient-to-r from-forest/90 via-ink/75 to-ink/40'
      : 'bg-gradient-to-r from-ink/90 via-ink/70 to-ink/35'

  return (
    <section
      className={`relative overflow-hidden rounded-xl border border-rule-strong bg-ink shadow-editorial ${className}`}
    >
      {/* Background video + crisp poster layer */}
      <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
        <img
          src={posterSrc}
          alt={alt}
          className="h-full w-full object-cover object-center scale-[1.01]"
        />
        {videoSrc && !failed && (
          <video
            ref={videoRef}
            src={videoSrc}
            poster={posterSrc}
            muted
            loop
            playsInline
            preload="metadata"
            onError={() => setFailed(true)}
            className={`absolute inset-0 h-full w-full object-cover object-center transition-opacity duration-700 ${
              isPlaying ? 'opacity-100' : 'opacity-0'
            }`}
          />
        )}
        <div className={`absolute inset-0 ${scrimClass}`} />
        <div className="absolute inset-0 bg-gradient-to-t from-ink/55 via-transparent to-transparent" />
      </div>

      {/* Foreground editorial content */}
      <div className={`relative z-10 ${contentClassName}`}>{children}</div>

      {/* Real Play / Pause control */}
      {videoSrc && !failed && (
        <div className="absolute bottom-3.5 right-3.5 z-20 flex items-center gap-2">
          <span className="hidden sm:inline font-mono text-xs tracking-wide text-paper/80 drop-shadow-sm">
            {isPlaying ? label : 'Paused'}
          </span>
          <button
            type="button"
            onClick={() => setIsPlaying((prev) => !prev)}
            aria-pressed={!isPlaying}
            aria-label={isPlaying ? 'Pause background video' : 'Play background video'}
            className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-paper/35 bg-ink/65 text-paper backdrop-blur-sm transition-colors hover:bg-ink/90 hover:border-paper/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-paper"
          >
            {isPlaying ? <PauseIcon className="h-3.5 w-3.5" /> : <PlayIcon className="h-3.5 w-3.5" />}
          </button>
        </div>
      )}
    </section>
  )
}
