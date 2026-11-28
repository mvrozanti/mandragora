import { Gtk } from "ags/gtk4"
import { createComputed, createState, For } from "ags"
import Popup from "../widget/Popup"
import { Chip, Empty, Icon, IconButton, Meter, Scroll } from "../widget/parts"
import { every, json, quiet } from "../lib/run"
import { closeCurrent } from "../lib/popups"

type Action = { id: string; label: string; icon: string; launch: boolean }
type Device = {
  id: string
  kind: string
  icon: string
  title: string
  lines: string[]
  battery: number | null
  charging: boolean
  low: boolean
  warn: string | null
  actions: Action[]
}
type Data = { devices: Device[] }

function DeviceCard({ d, run }: { d: Device; run: (d: Device, a: Action) => void }) {
  return (
    <box class="device-card" orientation={Gtk.Orientation.VERTICAL} spacing={10}>
      <box spacing={12}>
        <Icon name={d.icon} class="tile-glyph" />
        <box orientation={Gtk.Orientation.VERTICAL} valign={Gtk.Align.CENTER} hexpand>
          <label class="device-title" xalign={0} ellipsize={3} label={d.title} />
          {d.lines.map((line) => (
            <label class="device-detail" xalign={0} ellipsize={3} label={line} />
          ))}
        </box>
        {d.warn !== null && <Chip label={d.warn} icon="warning" class="error" />}
        {d.charging && <Chip label="Charging" icon="bolt" class="tonal" />}
      </box>
      {d.battery !== null && (
        <box spacing={10}>
          <box orientation={Gtk.Orientation.VERTICAL} valign={Gtk.Align.CENTER} hexpand>
            <Meter value={d.battery / 100} class={d.low ? "warn" : ""} />
          </box>
          <label class="caption strong" label={`${d.battery}%`} />
        </box>
      )}
      {d.actions.length > 0 && (
        <box spacing={8} homogeneous>
          {d.actions.map((a) => (
            <button class="button" onClicked={() => run(d, a)}>
              <box spacing={6} halign={Gtk.Align.CENTER}>
                <Icon name={a.icon} />
                <label label={a.label} />
              </box>
            </button>
          ))}
        </box>
      )}
    </box>
  )
}

export default function DevicesPopup() {
  const [data, setData] = createState<Data>({ devices: [] })
  const [busy, setBusy] = createState("")
  let stop: (() => void) | null = null

  const load = () => json<Data>(["devices-menu", "json"]).then(setData).catch(console.error)

  const run = async (d: Device, a: Action) => {
    if (a.launch) closeCurrent()
    else setBusy(`${a.label}: ${d.title}`)
    await quiet(["devices-menu", "act", d.id, a.id])
    setBusy("")
    load()
  }

  return (
    <Popup
      name="devices"
      width={400}
      icon="devices"
      title="Devices"
      subtitle={createComputed(() => {
        const b = busy()
        if (b) return `${b}…`
        const n = data().devices.length
        return n === 0 ? "Nothing connected" : n === 1 ? "1 connected" : `${n} connected`
      })}
      actions={<IconButton icon="refresh" tooltip="Refresh" onClicked={load} />}
      onOpen={() => (stop = every(5000, load))}
      onClose={() => {
        stop?.()
        stop = null
      }}
    >
      <Scroll maxHeight={560}>
        <box orientation={Gtk.Orientation.VERTICAL}>
          <For each={data((d) => d.devices)} id={(d: Device) => JSON.stringify(d)}>
            {(d: Device) => <DeviceCard d={d} run={run} />}
          </For>
          <box visible={data((d) => d.devices.length === 0)}>
            <Empty icon="devices" label="Nothing connected" />
          </box>
        </box>
      </Scroll>
    </Popup>
  )
}
