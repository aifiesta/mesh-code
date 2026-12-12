import { useEffect, useState } from 'react'
import { Wordmark } from './Logo'

/**
 * Connect, replace, or remove the Mesh API key.
 *
 * One component, two placements. As a `gate` it is the first-run screen; as
 * a `modal` it is how you change keys later — which had no route at all
 * before: the gate only ever appeared when NO key was stored, so anyone
 * whose key was picked up from the meshapi CLI had no way to set their own.
 *
 * The key is verified against the gateway before it is saved, so a typo
 * fails here rather than on the first prompt.
 */
export function KeyGate({ variant = 'gate', error, resultAt, hint, source, company, miloLink, onSave, onMilo, onMiloCancel, onClear, onClose }: {
  variant?: 'gate' | 'modal'
  error: string | null
  /** Bumped whenever ANY key.result lands — success or failure. */
  resultAt?: number
  hint?: string
  source?: string
  company?: string
  miloLink: string | null
  onSave: (key: string) => void
  onMilo: () => void
  onMiloCancel: () => void
  onClear?: () => void
  onClose?: () => void
}) {
  const [key, setKey] = useState('')
  const [sent, setSent] = useState(false)
  const [waiting, setWaiting] = useState(false)

  // Any result clears the pending state. Watching only `error` meant a
  // SUCCESS left the button reading "Verifying…" forever in modal mode —
  // the full-screen gate got away with it only because it unmounts.
  useEffect(() => { setSent(false); setWaiting(false) }, [error, resultAt])

  // And bound the wait regardless: if the engine never answers — dropped
  // socket, killed process — the button must still come back.
  useEffect(() => {
    if (!sent) return
    const t = setTimeout(() => setSent(false), 25000)
    return () => clearTimeout(t)
  }, [sent])
  useEffect(() => {
    if (!waiting) return
    const t = setTimeout(() => setWaiting(false), 330_000)   // the engine gives up at 300 s
    return () => clearTimeout(t)
  }, [waiting])
  useEffect(() => {
    if (variant !== 'modal' || !onClose) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [variant, onClose])

  const submit = () => { if (key.trim()) { onSave(key.trim()); setSent(true) } }

  const card = (
    <div className="gate-card">
      {variant === 'gate' ? (
        <div className="brand">
          <Wordmark className="gate-word" />
          <div className="gate-sub">Code</div>
        </div>
      ) : (
        <h2 className="gate-title">API key</h2>
      )}

      <p className="lede">
        {variant === 'gate'
          ? 'Sign in with your company’s Milo, or connect your own Mesh API key.'
          : source === 'Milo'
            ? <>Signed in with Milo{company && <> for {company}</>}. Your company sets this key’s budget and models.</>
            : hint
              ? <>Currently using <code>{hint}</code>{source && <> from {source}</>}. Paste a new key to replace it.</>
              : 'Paste a Mesh API key to connect.'}
      </p>

      {waiting ? (
        <div className="milo-wait" role="status">
          <span>Finish signing in in your browser.</span>
          {miloLink && <a href={miloLink} target="_blank" rel="noreferrer noopener">Open the page again</a>}
          <button className="btn ghost" onClick={() => { setWaiting(false); onMiloCancel() }}>Cancel</button>
        </div>
      ) : source !== 'Milo' && (
        <button className="btn primary wide milo-btn" onClick={() => { setWaiting(true); onMilo() }}>
          Sign in with Milo
        </button>
      )}

      <div className="gate-or">or paste a key</div>

      <label>
        {variant === 'gate' ? 'API key' : 'New key'}
        <input
          type="password"
          placeholder="rsk_…"
          value={key}
          autoFocus
          onChange={(e) => { setKey(e.target.value); setSent(false) }}
          onKeyDown={(e) => { if (e.key === 'Enter') submit() }}
        />
      </label>

      {error && !sent && !waiting && <div className="gate-error">{error}</div>}

      <div className="gate-actions">
        {variant === 'modal' && (
          <button className="btn ghost" onClick={onClose}>Cancel <kbd>esc</kbd></button>
        )}
        <div className="spacer" />
        {variant === 'modal' && onClear && (
          <button className="btn ghost danger" onClick={onClear}>Sign out</button>
        )}
        <button className="btn" disabled={!key.trim() || sent || waiting} onClick={submit}>
          {sent && !error ? 'Verifying…' : variant === 'gate' ? 'Connect' : 'Save key'}
        </button>
      </div>

      <p className="fine">
        Milo is how your company gives you Mesh Code. Using your own account?
        Get a key at <a href="https://app.meshapi.ai" target="_blank" rel="noreferrer noopener">app.meshapi.ai</a>.
        Keys are stored locally with owner-only permissions and are only ever sent
        to the Mesh gateway. Already using the meshapi CLI? Its key is picked
        up automatically.
      </p>
    </div>
  )

  if (variant === 'modal') {
    return <div className="modal-scrim" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}>{card}</div>
    </div>
  }
  return <div className="gate">{card}</div>
}
