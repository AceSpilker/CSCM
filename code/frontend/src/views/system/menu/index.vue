<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import PageShell from '@/components/PageShell.vue'
import Modal from '@/components/ui/Modal.vue'
import { toast, confirm } from '@/components/ui/feedback'
import { MENU_ICONS } from '@/assets/icons'
import { systemApi } from '@/api/auth'

const tree = ref<any[]>([])
const roles = ref<any[]>([])
const mod = ref(0)
const syncing = ref(false)

interface PermRow { id: number; kind: 'dir' | 'menu' | 'button'; title: string; name: string; permission: string; page: string; path: string; icon: string; hidden: boolean; node: any }
interface Module { title: string; icon: string; rows: PermRow[] }

/** 左侧导航：顶层目录 / 顶层页面各为一个模块；右侧列出其下页面与按钮权限项 */
const modules = computed<Module[]>(() => {
  const out: Module[] = []
  const collect = (dir: any, pages: any[], title: string, icon: string) => {
    const rows: PermRow[] = []
    for (const p of pages) {
      rows.push({ id: p.id, kind: p.type, title: p.title, name: p.name, permission: p.permission, page: dir ? dir.title : '顶层', path: p.path, icon: p.icon, hidden: p.hidden, node: p })
      for (const b of p.children || []) rows.push({ id: b.id, kind: 'button', title: b.title, name: b.name, permission: b.permission, page: p.title, path: '', icon: '', hidden: false, node: b })
    }
    if (rows.length) out.push({ title, icon, rows })
  }
  for (const n of tree.value) {
    if (n.type === 'dir') collect(n, n.children || [], n.title, n.icon)
    else collect(null, [n], n.title, n.icon)
  }
  return out
})
const current = computed(() => modules.value[mod.value] || { title: '', icon: 'link', rows: [] })
const grantedRoles = (perm: string) => roles.value.filter((r) => r.menuIds.some((id: number) => current.value.rows.find((x) => x.id === id)?.permission === perm)).map((r) => r.name)
const TYPE_TAG = (row: PermRow) => (row.kind === 'button' ? (/\b(manage|config)\b/.test(row.permission) ? ['tag-violet', '配置'] : ['tag-amber', '操作']) : row.permission.includes('view') || row.permission.includes('list') ? ['tag-blue', '菜单 / 只读'] : ['tag-amber', '操作'])

/* 编辑 / 新增 */
const dlg = reactive({ visible: false, saving: false, id: 0, form: { name: '', title: '', menu_type: 'button', icon: '', path: '', component: '', permission: '', visible: true, order: 1, parentId: null as number | null } })
const pickerOpen = ref(false)
function openCreate(type: 'dir' | 'menu' | 'button' = 'button') {
  const page = current.value.rows.find((r) => r.kind === 'menu' && !r.hidden)
  Object.assign(dlg, { visible: true, id: 0, form: { name: '', title: '', menu_type: type, icon: type === 'button' ? '' : 'link', path: '', component: '', permission: '', visible: true, order: (current.value.rows.length || 0) + 1, parentId: type === 'button' ? (page?.id ?? null) : null } })
  pickerOpen.value = false
}
function openEdit(row: PermRow) {
  const n = row.node
  Object.assign(dlg, { visible: true, id: row.id, form: { name: n.name, title: n.title, menu_type: n.type, icon: n.icon, path: n.path, component: n.component, permission: n.permission, visible: !n.hidden, order: n.order, parentId: n.parentId } })
  pickerOpen.value = false
}
const parentOptions = computed(() => {
  const out: { value: number; label: string }[] = []
  for (const n of tree.value) {
    if (n.type === 'dir') {
      out.push({ value: n.id, label: n.title })
      for (const c of n.children || []) if (c.type === 'menu' && c.id !== dlg.id) out.push({ value: c.id, label: `${n.title} / ${c.title}` })
    } else if (n.type === 'menu' && n.id !== dlg.id) out.push({ value: n.id, label: n.title })
  }
  return out
})
const nameTaken = computed(() => !!dlg.form.name && tree.value.some(function walk(n: any): boolean { return n.name === dlg.form.name && n.id !== dlg.id ? true : (n.children || []).some(walk) }))
async function save() {
  if (!dlg.form.name.trim() || !dlg.form.title.trim()) return toast.warn('路由名与显示名必填')
  if (nameTaken.value) return toast.warn('路由名已存在')
  if (dlg.form.menu_type !== 'dir' && !dlg.form.permission.trim()) return toast.warn('请填写权限标识')
  dlg.saving = true
  try {
    const body = { ...dlg.form, name: dlg.form.name.trim(), title: dlg.form.title.trim(), permission: dlg.form.permission.trim(), parentId: dlg.form.menu_type === 'dir' ? null : dlg.form.parentId }
    if (dlg.id) await systemApi.updateMenu(dlg.id, body)
    else await systemApi.createMenu(body)
    dlg.visible = false
    toast.success(dlg.id ? '权限项已更新' : '权限已创建', dlg.form.title)
    await load()
  } finally {
    dlg.saving = false
  }
}
async function remove(row?: PermRow) {
  if (!row) return
  if ((row.node.children || []).length) return toast.warn('存在子节点，请先删除子节点')
  const ok = await confirm({ title: '删除权限项', danger: true, okText: '确认删除', icon: 'trash', text: `删除「${row.title}」（${row.permission || row.name}）？删除后相关角色的该权限立即失效。` })
  if (!ok) return
  dlg.visible = false
  await systemApi.deleteMenu(row.id)
  toast.success('已删除', row.title)
  await load()
}
async function sync() {
  syncing.value = true
  try {
    const r: any = await systemApi.syncPermissions()
    if (!r.missing.length) toast.success('已从代码同步', `扫描 rbac_permissions 声明 ${r.declared} 项，均已登记，未发现新增权限`)
    else toast.warn('已从代码同步', `发现 ${r.missing.length} 个未登记权限：${r.missing.slice(0, 3).map((m: any) => m.permission).join('、')}${r.missing.length > 3 ? '…' : ''}`)
  } finally {
    syncing.value = false
  }
}

async function load() {
  const [t, r]: any[] = await Promise.all([systemApi.menus(), systemApi.roles()])
  tree.value = t
  roles.value = r
}
onMounted(load)
</script>

<template>
  <PageShell title="权限管理" desc="菜单、API 与操作按钮统一登记为权限项；新增功能时先登记权限，再分配给角色" layout="lay-nav">
    <template #actions>
      <button v-if="$can('system:menu:update')" class="btn" type="button" :disabled="syncing" @click="sync"><CIcon name="refresh" :class="{ spin: syncing }" />从代码同步</button>
      <button v-if="$can('system:menu:create')" class="btn" type="button" @click="openCreate('menu')"><CIcon name="plus" />新增菜单</button>
      <button v-if="$can('system:menu:create')" class="btn btn-primary" type="button" @click="openCreate('button')"><CIcon name="plus" />新增权限</button>
    </template>

    <div class="settings-nav">
      <div class="item" :class="{ active: mod === i }" v-for="(m, i) in modules" :key="m.title" @click="mod = i">
        <span style="width: 16px; text-align: center; display: inline-flex"><CIcon :name="m.icon || 'settings'" /></span>{{ m.title }}<span class="tag" style="margin-left: auto">{{ m.rows.length }}</span>
      </div>
    </div>

    <section class="card">
      <div class="card-head bordered">
        <div style="min-width: 0">
          <h3 class="card-title"><CIcon :name="current.icon || 'settings'" />{{ current.title }} · 权限项</h3>
          <div class="card-sub">共 {{ current.rows.length }} 项 · 权限串三段式 app:resource:action；路由名 / 路径 / 图标可在编辑中调整</div>
        </div>
      </div>
      <div class="card-body flush">
        <div class="scroll-area">
          <table class="tbl">
            <thead>
              <tr><th>权限标识</th><th>名称</th><th>类型</th><th class="col-lg">路由 / 路径</th><th class="col-md">已授权角色</th><th>状态</th><th class="r"></th></tr>
            </thead>
            <tbody>
              <tr v-for="row in current.rows" :key="row.id" class="clickable" @click="openEdit(row)">
                <td><span class="tag tag-mono">{{ row.permission || '—' }}</span></td>
                <td><span style="display: inline-flex; align-items: center; gap: 8px"><span v-if="row.icon" class="ticon bg-blue" style="width: 26px; height: 26px; border-radius: 8px"><CIcon :name="row.icon" :size="14" /></span><b style="font-weight: 600" :style="row.hidden ? 'color: var(--t3)' : ''">{{ row.title }}<span v-if="row.hidden" class="tag" style="margin-left: 6px">隐藏</span></b></span><div class="sub mono ellipsis" style="max-width: 140px">{{ row.name }}</div></td>
                <td><span class="tag" :class="TYPE_TAG(row)[0]">{{ TYPE_TAG(row)[1] }}</span></td>
                <td class="col-lg"><span class="mono" style="font-size: 12px; color: var(--t2)">{{ row.path || row.page }}</span></td>
                <td class="col-md nw"><div class="chips" style="flex-wrap: nowrap"><span v-for="n in grantedRoles(row.permission).slice(0, 3)" :key="n" class="tag">{{ n.slice(0, 4) }}</span><span v-if="grantedRoles(row.permission).length > 3" class="tag">+{{ grantedRoles(row.permission).length - 3 }}</span></div></td>
                <td><span class="tag tag-green">启用</span></td>
                <td class="r" @click.stop><div class="actions"><button v-if="$can('system:menu:update')" class="btn btn-ghost btn-xs" type="button" title="编辑" @click="openEdit(row)"><CIcon name="edit" /></button></div></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <Modal v-model="dlg.visible" :title="dlg.id ? '编辑权限项' : '新增权限'" width="w-sm">
      <div class="form-grid" style="grid-template-columns: minmax(0, 1fr)">
        <div class="field"><label>类型</label>
          <div class="radio-cards">
            <div v-for="t in [['dir', '目录', '分组'], ['menu', '菜单', '页面 / 只读'], ['button', '按钮', '操作权限']]" :key="t[0]" class="rc" :class="{ active: dlg.form.menu_type === t[0] }" @click="dlg.form.menu_type = t[0]"><b>{{ t[1] }}</b><span>{{ t[2] }}</span></div>
          </div>
        </div>
        <div v-if="dlg.form.menu_type !== 'dir'" class="field"><label>所属{{ dlg.form.menu_type === 'button' ? '页面' : '目录 / 页面' }}</label>
          <select v-model="dlg.form.parentId" class="fselect"><option :value="null">（顶层）</option><option v-for="o in parentOptions" :key="o.value" :value="o.value">{{ o.label }}</option></select>
        </div>
        <div v-if="dlg.form.menu_type !== 'dir'" class="field"><label>权限标识<span class="req">*</span></label><input v-model="dlg.form.permission" class="finput mono" placeholder="cert:certificate:export" :disabled="dlg.id > 0" /><div class="hint">{{ dlg.id ? '权限标识创建后不可修改' : '创建后不可修改；需与后端 rbac_permissions 声明一致' }}</div></div>
        <div class="field"><label>名称<span class="req">*</span></label><input v-model="dlg.form.title" class="finput" placeholder="导出证书" /></div>
        <div class="field"><label>路由名（唯一）<span class="req">*</span></label><input v-model="dlg.form.name" class="finput mono" placeholder="CertificateExport" :class="{ 'is-bad': nameTaken }" /><div v-if="nameTaken" class="hint" style="color: var(--red-text)">路由名已存在</div></div>
        <template v-if="dlg.form.menu_type !== 'button'">
          <div class="field"><label>图标</label>
            <div style="position: relative">
              <button class="finput" style="display: flex; align-items: center; gap: 8px; text-align: left; width: 100%" type="button" @click="pickerOpen = !pickerOpen"><CIcon :name="dlg.form.icon || 'link'" /><span class="mono" style="font-size: 12.5px">{{ dlg.form.icon || '选择图标' }}</span><CIcon name="chevron-down" style="margin-left: auto" :size="14" /></button>
              <div v-if="pickerOpen" class="icon-picker">
                <div v-for="g in MENU_ICONS" :key="g.group" style="margin-bottom: 6px"><div class="muted" style="font-size: 11.5px; margin-bottom: 4px">{{ g.group }}</div>
                  <span v-for="n in g.names" :key="n" class="icon-cell" :class="{ active: dlg.form.icon === n }" :title="n" @click="((dlg.form.icon = n), (pickerOpen = false))"><CIcon :name="n" :size="16" /></span>
                </div>
              </div>
            </div>
          </div>
          <div class="field"><label>路由路径</label><input v-model="dlg.form.path" class="finput mono" placeholder="certificates" /></div>
          <div class="field"><label>组件路径</label><input v-model="dlg.form.component" class="finput mono" placeholder="cert/certificates/index" /></div>
        </template>
        <div class="field"><label>排序</label><input v-model.number="dlg.form.order" class="finput" type="number" min="0" /></div>
        <div v-if="dlg.form.menu_type !== 'button'" class="switch-row" style="margin-top: 4px"><div><b>在菜单中显示</b><span>{{ dlg.form.visible ? '显示在侧边栏' : '仅注册路由（详情页等）' }}</span></div><button class="switch" :class="{ on: dlg.form.visible }" type="button" @click="dlg.form.visible = !dlg.form.visible" /></div>
      </div>
      <template #foot>
        <button v-if="dlg.id" class="btn btn-danger" style="margin-right: auto" type="button" @click="remove(current.rows.find((r) => r.id === dlg.id)!)"><CIcon name="trash" />删除</button>
        <button class="btn" type="button" @click="dlg.visible = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="dlg.saving || nameTaken" @click="save"><CIcon name="check" />{{ dlg.id ? '保存' : '创建' }}</button>
      </template>
    </Modal>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
.is-bad { border-color: var(--red); }
.icon-picker { position: absolute; z-index: 5; top: calc(100% + 6px); left: 0; right: 0; background: #fff; border: 1px solid var(--border); border-radius: 12px; box-shadow: var(--sh); padding: 12px; max-height: 260px; overflow: auto; }
.icon-cell { display: inline-flex; width: 32px; height: 32px; border-radius: 9px; align-items: center; justify-content: center; color: var(--t2); cursor: pointer; border: 1px solid transparent; }
.icon-cell:hover { background: var(--surface-2); color: var(--p); }
.icon-cell.active { background: var(--p-weak); border-color: #c9d4ff; color: var(--p-strong); }
</style>
