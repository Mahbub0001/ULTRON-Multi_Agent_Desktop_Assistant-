import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import type { AvatarMeshData } from '../types'

interface Props {
  state: string
  speaking: boolean
  muted: boolean
  audioLevel: number
  visemeOpen?: number
  visemeWide?: number
  primaryColor?: string
  accentColor?: string
  showSurface?: boolean
  showWireframe?: boolean
  height?: number
}

function hexToRgb(hex: string): [number, number, number] {
  const clean = hex.replace('#', '').trim()
  if (clean.length === 6) {
    const n = parseInt(clean, 16)
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
  }
  return [0, 212, 255]
}

function blendRgb(bg: [number, number, number], fg: [number, number, number], f: number): string {
  const k = Math.max(0, Math.min(1, f))
  return `rgb(${Math.round(bg[0] + (fg[0] - bg[0]) * k)},${Math.round(bg[1] + (fg[1] - bg[1]) * k)},${Math.round(bg[2] + (fg[2] - bg[2]) * k)})`
}

const CAM_D = 4.6
const BROW_LIFT = 0.14
const EQ_BARS = 33

/**
 * Software-rendered canonical MediaPipe holographic low-poly head.
 * Matches ULTRON's signature cyan faceted face, glowing orange irises,
 * live viseme lip-sync, scan line, SPEAKING readout, and waveform bars.
 */
export function HoloAvatarCanvas({
  state,
  speaking,
  muted,
  audioLevel,
  visemeOpen = 0,
  visemeWide = 0,
  primaryColor = '#00d4ff',
  accentColor = '#ff6b00',
  showSurface = true,
  showWireframe = true,
  height = 370,
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const [mesh, setMesh] = useState<AvatarMeshData | null>(null)
  const liveRef = useRef({ state, speaking, muted, audioLevel, visemeOpen, visemeWide, primaryColor, accentColor, showSurface, showWireframe })
  liveRef.current = { state, speaking, muted, audioLevel, visemeOpen, visemeWide, primaryColor, accentColor, showSurface, showWireframe }

  useEffect(() => {
    let active = true
    api.get<AvatarMeshData>('/api/avatar/mesh')
      .then((data) => { if (active) setMesh(data) })
      .catch(() => { /* backend starting */ })
    return () => { active = false }
  }, [])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    let raf = 0
    let last = performance.now()
    let t = 0
    let sway = 0
    let mouth = 0
    let wide = 0
    let brow = 0
    let glow = 0
    let scan = -1.6
    let blink = 0
    let nextBlink = 3.2
    let gazeX = 0
    let gazeY = 0
    let gazeTgtX = 0
    let gazeTgtY = 0
    let nextGaze = 1.4
    const eqSmooth = new Float32Array(EQ_BARS)

    const render = (now: number) => {
      const dt = Math.max(0.001, Math.min(0.08, (now - last) / 1000))
      last = now
      const cfg = liveRef.current
      const liveSpeak = cfg.speaking && !cfg.muted
      t += dt

      // Synthetic smooth modulation when speaking in preview mode with zero external PCM
      const ampTarget = cfg.muted
        ? 0
        : liveSpeak
          ? (cfg.audioLevel > 0.03 ? cfg.audioLevel : 0.35 + 0.35 * Math.abs(Math.sin(t * 7.8) * Math.sin(t * 3.1 + 0.8)))
          : cfg.audioLevel * 0.65

      glow += (ampTarget - glow) * (ampTarget > glow ? 0.32 : 0.12)
      const mouthTarget = liveSpeak
        ? Math.min(1, (cfg.visemeOpen > 0.02 ? cfg.visemeOpen * 0.95 : ampTarget * 0.92))
        : 0
      mouth += (mouthTarget - mouth) * (mouthTarget > mouth ? 0.38 : 0.25)
      const wideTarget = liveSpeak ? (cfg.visemeWide || Math.sin(t * 4.7) * 0.25) : 0
      wide += (wideTarget - wide) * 0.2

      const st = (cfg.state || '').toUpperCase()
      const thinking = st === 'THINKING' || st === 'PROCESSING'
      const asleep = st === 'SLEEPING' || st === 'STANDBY' || st === 'OFFLINE'
      const browTarget = thinking ? -0.25 : liveSpeak ? 0.28 * glow : 0.05
      brow += (browTarget - brow) * 0.12

      const speed = (cfg.muted ? 0.5 : 1.0) * (liveSpeak ? 1.25 : 1.0)
      sway += dt * speed
      const yaw = 0.22 * Math.sin(sway * 0.34) + 0.07 * Math.sin(sway * 0.78 + 1.1)
      const pitch = 0.05 * Math.sin(sway * 0.25 + 0.7) - mouth * 0.025

      scan += dt * (0.55 + 1.4 * glow)
      if (scan > 1.35) scan = -1.75

      if (blink > 0) {
        blink = Math.max(0, blink - dt * 8.5)
      } else if (t >= nextBlink) {
        blink = asleep ? 0.8 : 1.0
        nextBlink = t + (thinking ? 5.2 : 3.2) + Math.random() * 2.8
      }

      if (t >= nextGaze) {
        gazeTgtX = thinking ? (Math.random() > 0.5 ? 0.65 : -0.65) : (Math.random() * 2 - 1) * 0.45
        gazeTgtY = thinking ? 0.3 : (Math.random() * 2 - 1) * 0.22
        nextGaze = t + (liveSpeak ? 0.8 : 1.8) + Math.random() * 2.0
      }
      gazeX += (gazeTgtX - gazeX) * 0.24
      gazeY += (gazeTgtY - gazeY) * 0.24

      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      const rect = canvas.getBoundingClientRect()
      const w = Math.max(240, rect.width)
      const h = Math.max(260, rect.height)
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr)
        canvas.height = Math.round(h * dpr)
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)

      const bgRgb: [number, number, number] = [1, 10, 16]
      const priRgb = hexToRgb(cfg.primaryColor)
      const accRgb = hexToRgb(cfg.accentColor)

      ctx.fillStyle = '#010a10'
      ctx.fillRect(0, 0, w, h)

      // Subtle holographic dot matrix backdrop
      ctx.fillStyle = `rgba(${priRgb[0]},${priRgb[1]},${priRgb[2]},0.09)`
      const step = 36
      for (let gx = (w % step) / 2; gx < w; gx += step) {
        for (let gy = (h % step) / 2; gy < h; gy += step) {
          ctx.fillRect(gx, gy, 1.5, 1.5)
        }
      }

      const cx = w * 0.5
      const cy = h * 0.39
      const r = Math.min(w * 0.28, h * 0.295)

      // Cyan radial aura
      const aura = ctx.createRadialGradient(cx, cy, r * 0.08, cx, cy, r * 2.1)
      aura.addColorStop(0, `rgba(${priRgb[0]},${priRgb[1]},${priRgb[2]},${0.18 + 0.24 * glow})`)
      aura.addColorStop(0.42, `rgba(${priRgb[0]},${priRgb[1]},${priRgb[2]},${0.09 + 0.14 * glow})`)
      aura.addColorStop(1, 'rgba(0,0,0,0)')
      ctx.fillStyle = aura
      ctx.beginPath()
      ctx.arc(cx, cy, r * 2.1, 0, Math.PI * 2)
      ctx.fill()

      if (mesh) {
        const n = mesh.verts.length
        const vx = new Float32Array(n)
        const vy = new Float32Array(n)
        const vz = new Float32Array(n)
        const nx = new Float32Array(n)
        const ny = new Float32Array(n)
        const nz = new Float32Array(n)
        const xs = new Float32Array(n)
        const ys = new Float32Array(n)

        const cyA = Math.cos(yaw), syA = Math.sin(yaw)
        const cpA = Math.cos(pitch), spA = Math.sin(pitch)
        const m00 = cyA, m02 = syA
        const m10 = spA * syA, m11 = cpA, m12 = -spA * cyA
        const m20 = -cpA * syA, m21 = spA, m22 = cpA * cyA
        const [, py, pz] = mesh.jaw_pivot
        const lc0 = mesh.lip_centre[0], lc1 = mesh.lip_centre[1]
        const jawMax = mesh.jaw_max

        for (let i = 0; i < n; i++) {
          let x = mesh.verts[i][0]
          let y = mesh.verts[i][1]
          let z = mesh.verts[i][2]
          if (Math.abs(brow) > 0.004) y += mesh.brow[i] * brow * BROW_LIFT
          if (Math.abs(wide) > 0.01 && mouth > 0) {
            const k = mesh.lips[i] * wide * mouth
            x += k * (x - lc0) * 0.55
            y += k * (y - lc1) * 0.3
            z -= k * 0.055
          }
          if (mouth > 0.004) {
            const ang = mesh.jaw[i] * mouth * jawMax
            const sa = Math.sin(ang), ca = Math.cos(ang)
            const dy = y - py, dz = z - pz
            y = py + dy * ca - dz * sa
            z = pz + dy * sa + dz * ca
          }
          const rx = m00 * x + m02 * z
          const ry = m10 * x + m11 * y + m12 * z
          const rz = m20 * x + m21 * y + m22 * z
          vx[i] = rx; vy[i] = ry; vz[i] = rz

          const n0 = mesh.normals[i]
          nx[i] = m00 * n0[0] + m02 * n0[2]
          ny[i] = m10 * n0[0] + m11 * n0[1] + m12 * n0[2]
          nz[i] = m20 * n0[0] + m21 * n0[1] + m22 * n0[2]

          const denom = Math.max(0.35, CAM_D - rz)
          const k = (CAM_D / denom) * r
          xs[i] = cx + rx * k
          ys[i] = cy - ry * k
        }

        // 1. Flat-shaded lit cyan facets
        if (cfg.showSurface) {
          const items: Array<{ key: number; a: number; b: number; c: number; bright: number }> = []
          for (let i = 0; i < mesh.faces.length; i++) {
            const f = mesh.faces[i]
            const a = f[0], b = f[1], c = f[2]
            const area = Math.abs((xs[b] - xs[a]) * (ys[c] - ys[a]) - (xs[c] - xs[a]) * (ys[b] - ys[a]))
            if (area <= 2.2) continue

            const e1x = vx[b] - vx[a], e1y = vy[b] - vy[a], e1z = vz[b] - vz[a]
            const e2x = vx[c] - vx[a], e2y = vy[c] - vy[a], e2z = vz[c] - vz[a]
            let fx = e1y * e2z - e1z * e2y
            let fy = e1z * e2x - e1x * e2z
            let fz = e1x * e2y - e1y * e2x
            const len = Math.max(1e-9, Math.hypot(fx, fy, fz))
            fx /= len; fy /= len; fz /= len

            const dot = fx * (nx[a] + nx[b] + nx[c]) + fy * (ny[a] + ny[b] + ny[c]) + fz * (nz[a] + nz[b] + nz[c])
            if (dot === 0) continue
            if (dot < 0) { fx = -fx; fy = -fy; fz = -fz }
            if (fz <= 0.015) continue

            const fres = Math.pow(Math.max(0, 1 - fz), 1.7)
            const lam = Math.max(0, Math.min(1, fx * -0.55 + fy * 0.5 + fz * 0.52))
            let bright = 0.26 + 0.2 * fres + 0.66 * Math.pow(lam, 1.05)
            bright *= (mesh.fade[a] + mesh.fade[b] + mesh.fade[c]) / 3
            bright *= 0.88 + 0.24 * glow
            const depth = (vz[a] + vz[b] + vz[c]) / 3
            items.push({ key: mesh.face_group[i] * 1000 + depth, a, b, c, bright })
          }
          items.sort((p, q) => p.key - q.key)
          for (const it of items) {
            ctx.fillStyle = blendRgb(bgRgb, priRgb, it.bright)
            ctx.beginPath()
            ctx.moveTo(xs[it.a], ys[it.a])
            ctx.lineTo(xs[it.b], ys[it.b])
            ctx.lineTo(xs[it.c], ys[it.c])
            ctx.closePath()
            ctx.fill()
          }
        }

        // 2. Structure wireframe overlay + energy sweep scan line
        if (cfg.showWireframe) {
          const skinRgb: [number, number, number] = cfg.showSurface
            ? [
                Math.round(bgRgb[0] + (priRgb[0] - bgRgb[0]) * 0.52),
                Math.round(bgRgb[1] + (priRgb[1] - bgRgb[1]) * 0.52),
                Math.round(bgRgb[2] + (priRgb[2] - bgRgb[2]) * 0.52),
              ]
            : bgRgb
          ctx.lineWidth = 0.9
          for (let i = 0; i < mesh.edges.length; i++) {
            const e0 = mesh.edges[i][0], e1 = mesh.edges[i][1]
            const avgNz = 0.5 * (nz[e0] + nz[e1])
            if (cfg.showSurface && avgNz < -0.05) continue
            const fres = Math.pow(Math.abs(1 - Math.abs(avgNz)), 1.5)
            const avgY = 0.5 * (vy[e0] + vy[e1])
            const scanGlow = 0.35 * Math.exp(-Math.pow((avgY - scan) / 0.14, 2))
            const alpha = Math.min(0.95, (0.14 + 0.42 * fres + scanGlow) * 0.5 * (mesh.fade[e0] + mesh.fade[e1]) * (0.8 + 0.4 * glow))
            if (alpha < 0.05) continue
            ctx.strokeStyle = cfg.showSurface
              ? blendRgb(skinRgb, priRgb, alpha * 0.85)
              : `rgba(${priRgb[0]},${priRgb[1]},${priRgb[2]},${alpha})`
            ctx.beginPath()
            ctx.moveTo(xs[e0], ys[e0])
            ctx.lineTo(xs[e1], ys[e1])
            ctx.stroke()
          }
        }

        // 3. Eyes (orange glowing irises & pupils), brows, and animated mouth
        const face = Math.pow(Math.max(0, Math.cos(yaw) * Math.cos(pitch)), 2)
        const vis = 1 - blink
        if (face > 0.02) {
          for (const key of ['eye_l', 'eye_r'] as const) {
            const idx = mesh.landmarks[key]
            let midY = 0
            let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity
            for (const i of idx) midY += ys[i]
            midY /= idx.length

            ctx.beginPath()
            idx.forEach((vIdx, j) => {
              const ex = xs[vIdx]
              const ey = vis < 0.999 ? midY + (ys[vIdx] - midY) * Math.max(0.06, vis) : ys[vIdx]
              if (ex < minX) minX = ex; if (ex > maxX) maxX = ex
              if (ey < minY) minY = ey; if (ey > maxY) maxY = ey
              if (j === 0) ctx.moveTo(ex, ey); else ctx.lineTo(ex, ey)
            })
            ctx.closePath()
            ctx.fillStyle = blendRgb(bgRgb, priRgb, 0.09)
            ctx.fill()
            ctx.strokeStyle = `rgba(${priRgb[0]},${priRgb[1]},${priRgb[2]},${0.82 * face})`
            ctx.lineWidth = 1.25
            ctx.stroke()

            if (vis > 0.35) {
              const bw = maxX - minX, bh = maxY - minY
              const gx = (minX + maxX) / 2 + gazeX * bw * 0.14
              const gy = (minY + maxY) / 2 + gazeY * bh * 0.18
              const rad = Math.min(bh * 0.62, bw * 0.21)
              // Soft iris glow
              ctx.fillStyle = `rgba(${accRgb[0]},${accRgb[1]},${accRgb[2]},${(0.32 + 0.28 * glow) * face * vis})`
              ctx.beginPath()
              ctx.ellipse(gx, gy, rad * 1.45, rad * 1.25 * vis, 0, 0, Math.PI * 2)
              ctx.fill()
              // Bright orange iris
              ctx.fillStyle = `rgba(${accRgb[0]},${accRgb[1]},${accRgb[2]},${0.92 * face * vis})`
              ctx.beginPath()
              ctx.ellipse(gx, gy, rad, rad * vis, 0, 0, Math.PI * 2)
              ctx.fill()
              // Core pupil
              ctx.fillStyle = `rgba(20,6,0,${0.95 * face * vis})`
              ctx.beginPath()
              ctx.ellipse(gx, gy, rad * 0.36, rad * 0.36 * vis, 0, 0, Math.PI * 2)
              ctx.fill()
              // Catchlight
              ctx.fillStyle = `rgba(255,220,160,${0.85 * face * vis})`
              ctx.beginPath()
              ctx.arc(gx - rad * 0.25, gy - rad * 0.22 * vis, Math.max(1, rad * 0.18), 0, Math.PI * 2)
              ctx.fill()
            }
          }

          // Brows
          ctx.strokeStyle = `rgba(${priRgb[0]},${priRgb[1]},${priRgb[2]},${0.6 * face})`
          ctx.lineWidth = 1.6
          for (const key of ['brow_l', 'brow_r'] as const) {
            const idx = mesh.landmarks[key]
            ctx.beginPath()
            idx.forEach((vIdx, j) => {
              if (j === 0) ctx.moveTo(xs[vIdx], ys[vIdx]); else ctx.lineTo(xs[vIdx], ys[vIdx])
            })
            ctx.stroke()
          }

          // Inner lip cavity & teeth
          const lipsIn = mesh.landmarks.lips_in
          let lMinY = Infinity, lMaxY = -Infinity
          for (const i of lipsIn) { if (ys[i] < lMinY) lMinY = ys[i]; if (ys[i] > lMaxY) lMaxY = ys[i] }
          ctx.beginPath()
          lipsIn.forEach((vIdx, j) => {
            if (j === 0) ctx.moveTo(xs[vIdx], ys[vIdx]); else ctx.lineTo(xs[vIdx], ys[vIdx])
          })
          ctx.closePath()
          if (mouth > 0.025) {
            ctx.fillStyle = blendRgb(bgRgb, priRgb, 0.06 + 0.06 * mouth)
            ctx.fill()
            // Upper teeth bar
            const upper = [...lipsIn.slice(10), lipsIn[0]]
            const th = Math.max(1.5, (lMaxY - lMinY) * 0.26)
            ctx.beginPath()
            upper.forEach((vIdx, j) => {
              if (j === 0) ctx.moveTo(xs[vIdx], ys[vIdx]); else ctx.lineTo(xs[vIdx], ys[vIdx])
            })
            for (let j = upper.length - 1; j >= 0; j--) {
              const vIdx = upper[j]
              ctx.lineTo(xs[vIdx], ys[vIdx] + th)
            }
            ctx.closePath()
            ctx.fillStyle = blendRgb(bgRgb, priRgb, 0.62 + 0.22 * mouth)
            ctx.fill()
          }
          ctx.strokeStyle = `rgba(${priRgb[0]},${priRgb[1]},${priRgb[2]},${(0.62 + 0.3 * mouth) * face})`
          ctx.lineWidth = 1.3
          ctx.stroke()

          // Outer lips
          ctx.beginPath()
          mesh.landmarks.lips_out.forEach((vIdx, j) => {
            if (j === 0) ctx.moveTo(xs[vIdx], ys[vIdx]); else ctx.lineTo(xs[vIdx], ys[vIdx])
          })
          ctx.closePath()
          ctx.strokeStyle = `rgba(${priRgb[0]},${priRgb[1]},${priRgb[2]},${0.42 * face})`
          ctx.lineWidth = 1.0
          ctx.stroke()
        }
      }

      // 4. Status indicator + label (matches uploaded screenshot: orange dot + SPEAKING)
      const labelY = h - 54
      const label = cfg.muted ? 'MUTED' : st || (liveSpeak ? 'SPEAKING' : 'LISTENING')
      const dotColor = cfg.muted ? '#ff3355' : liveSpeak ? cfg.accentColor : st === 'THINKING' ? '#ffcc00' : cfg.primaryColor

      ctx.font = '700 13px "JetBrains Mono", monospace'
      const textW = ctx.measureText(label).width
      const startX = cx - (textW + 16) / 2
      ctx.fillStyle = dotColor
      ctx.beginPath()
      ctx.arc(startX + 4, labelY - 4, 4.2, 0, Math.PI * 2)
      ctx.fill()
      ctx.fillStyle = dotColor
      ctx.fillText(label, startX + 16, labelY)

      // 5. Symmetric 33-bar audio waveform equalizer
      const eqW = Math.min(w * 0.72, 340)
      const barGap = 2.5
      const barW = Math.max(3, (eqW - barGap * (EQ_BARS - 1)) / EQ_BARS)
      const eqX0 = cx - eqW / 2
      const eqBaseY = h - 18
      const maxBarH = 24
      for (let i = 0; i < EQ_BARS; i++) {
        const norm = (i - (EQ_BARS - 1) / 2) / ((EQ_BARS - 1) / 2)
        const env = Math.exp(-norm * norm * 1.45)
        const wave = liveSpeak
          ? 0.25 + 0.75 * Math.abs(Math.sin(t * 7.2 + i * 0.55) * Math.cos(t * 3.9 - i * 0.32))
          : 0.14 + 0.22 * Math.abs(Math.sin(t * 2.1 + i * 0.4))
        const targetH = Math.max(2.5, (liveSpeak ? 0.35 + glow * 0.95 : 0.18 + glow * 0.6) * wave * env * maxBarH)
        eqSmooth[i] += (targetH - eqSmooth[i]) * 0.28
        const bh = eqSmooth[i]
        const alpha = 0.48 + 0.48 * Math.min(1, bh / maxBarH)
        ctx.fillStyle = `rgba(${priRgb[0]},${priRgb[1]},${priRgb[2]},${alpha})`
        ctx.fillRect(eqX0 + i * (barW + barGap), eqBaseY - bh, barW, bh)
      }

      raf = requestAnimationFrame(render)
    }

    raf = requestAnimationFrame(render)
    return () => cancelAnimationFrame(raf)
  }, [mesh])

  return (
    <canvas
      ref={canvasRef}
      style={{ width: '100%', height: `${height}px`, display: 'block', borderRadius: 10 }}
      aria-label={`ULTRON animated holographic head — status ${muted ? 'Muted' : state}`}
    />
  )
}
