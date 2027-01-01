import { Gtk } from "ags/gtk4"
import { createState } from "ags"
import Popup from "../widget/Popup"
import { Icon, Meter, Segmented } from "../widget/parts"
import { every, json, quiet } from "../lib/run"

type Mode = "performance" | "power" | "cool"
type Strength = "light" | "medium" | "strong"
type Part = { watts?: number | null; temp?: number | null; cap_mhz: number | null }
type Data = {
  mode: Mode
  strength: Strength
  locked: boolean
  cpu: Part
  gpu: Part & { limited: boolean }
  background: { limited: boolean }
  applying?: boolean
}

const MODES: { value: Mode; label: string; icon: string }[] = [
  { value: "performance", label: "Performance", icon: "bolt" },
  { value: "power", label: "Power saving", icon: "eco" },
  { value: "cool", label: "Cool", icon: "ac_unit" },
]

const STRENGTHS: { value: Strength; label: string }[] = [
  { value: "light", label: "Light" },
  { value: "medium", label: "Medium" },
  { value: "strong", label: "Strong" },
]

// What each part draws at full speed with no limits; only sets the meters' scale.
const CPU_FULL_W = 230
const GPU_FULL_W = 300

const ghz = (mhz: number) => `${(mhz / 1000).toFixed(1)} GHz`

function limits(d: Data): string {
  return [
    d.cpu.cap_mhz ? `CPU up to ${ghz(d.cpu.cap_mhz)}` : "CPU limit not active",
    d.gpu.limited && d.gpu.cap_mhz ? `GPU up to ${ghz(d.gpu.cap_mhz)}` : "GPU limit not active",
    d.background.limited ? "background jobs slowed" : "background jobs not slowed",
  ].join(" · ")
}

function problem(d: Data): string {
  if (d.mode === "cool" || d.applying) return ""
  if (d.gpu.cap_mhz || d.background.limited) return "A cool mode limit is still on. Choose the mode again."
  if (d.locked) return "Power saving has no effect while a game runs. Cool does."
  return ""
}

export default function PerformancePopup() {
  const [data, setData] = createState<Data>({
    mode: "performance",
    strength: "medium",
    locked: false,
    cpu: { cap_mhz: null },
    gpu: { cap_mhz: null, limited: false },
    background: { limited: false },
  })
  let stop: (() => void) | null = null
  // Every click starts a new turn; a reading begun in an older one would show the previous mode.
  let turn = 0

  const poll = () => {
    const mine = turn
    return json<Data>(["eppctl", "json"])
      .then((d) => {
        if (mine === turn) setData(d)
      })
      .catch((e) => console.error(e))
  }

  const choose = async (mode: Mode, strength?: Strength) => {
    const mine = ++turn
    setData({ ...data.peek(), mode, strength: strength ?? data.peek().strength, applying: true })
    await quiet(["eppctl", "set", mode, ...(strength ? [strength] : [])])
    if (mine !== turn) return
    turn++
    await poll()
  }

  const Tile = (props: { icon: string; label: string; full: number; part: (d: Data) => Part }) => {
    const watts = data((d) => props.part(d).watts ?? null)
    return (
      <box class="tile" orientation={Gtk.Orientation.VERTICAL} spacing={8}>
        <box spacing={8}>
          <Icon name={props.icon} class="tile-glyph" />
          <label class="caption" label={props.label} xalign={0} hexpand />
          <label
            class="caption strong"
            label={data((d) => {
              const t = props.part(d).temp
              return t == null ? "" : `${Math.round(t)} °C`
            })}
          />
        </box>
        <box>
          <label class="figure" label={watts((w) => (w == null ? "–" : `${Math.round(w)}`))} />
          <label class="unit" label="W" valign={Gtk.Align.END} />
        </box>
        <Meter value={watts((w) => Math.min((w ?? 0) / props.full, 1))} />
      </box>
    )
  }

  return (
    <Popup
      name="performance"
      width={420}
      icon={data((d) => MODES.find((m) => m.value === d.mode)?.icon ?? "bolt")}
      title="Performance"
      subtitle={data((d) =>
        d.cpu.watts == null || d.gpu.watts == null
          ? "Heat from the CPU and GPU"
          : `CPU and GPU give off ${Math.round(d.cpu.watts + d.gpu.watts)} W of heat`,
      )}
      onOpen={() => {
        // The full reading takes half a second; this keeps the old mode from flashing up first.
        json<{ class: Mode }>(["eppctl", "status"])
          .then((now) => setData({ ...data.peek(), mode: now.class }))
          .catch((e) => console.error(e))
        stop = every(2000, poll)
      }}
      onClose={() => {
        stop?.()
        stop = null
      }}
    >
      <Segmented options={MODES} selected={data((d) => d.mode)} onSelect={(m) => choose(m)} />

      <revealer
        transitionType={Gtk.RevealerTransitionType.SLIDE_DOWN}
        transitionDuration={200}
        revealChild={data((d) => d.mode === "cool")}
      >
        <box class="cool-strength" orientation={Gtk.Orientation.VERTICAL} spacing={8}>
          <label class="caption" xalign={0} label="Cooling strength" />
          <Segmented
            options={STRENGTHS}
            selected={data((d) => d.strength)}
            onSelect={(s) => choose("cool", s)}
          />
          <label
            class="caption"
            xalign={0}
            wrap
            label={data((d) => (d.applying ? "Applying…" : limits(d)))}
          />
        </box>
      </revealer>

      <label
        class="caption mode-problem"
        xalign={0}
        wrap
        visible={data((d) => problem(d) !== "")}
        label={data(problem)}
      />

      <box spacing={10} homogeneous class="heat-row">
        <Tile icon="memory" label="CPU" full={CPU_FULL_W} part={(d) => d.cpu} />
        <Tile icon="developer_board" label="GPU" full={GPU_FULL_W} part={(d) => d.gpu} />
      </box>
    </Popup>
  )
}
