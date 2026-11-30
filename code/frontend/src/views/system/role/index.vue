<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import PageShell from '@/components/PageShell.vue'
import CardShell from '@/components/CardShell.vue'
import Modal from '@/components/ui/Modal.vue'
import Drawer from '@/components/ui/Drawer.vue'
import { toast, confirm } from '@/components/ui/feedback'
import { systemApi } from '@/api/auth'

const roles = ref<any[]>([])
const tree = ref<any[]>([])
const saving = ref(false)

const ROLE_ICON: Record<string, string> = { super_admin: 'shield-check', sys_admin: 'settings', cert_admin: 'award', ops: 'server', viewer: 'eye' }
const ROLE_COLOR: Record<string, string> = { super_admin: '#ef4444', sys_admin: '#3d63f5', cert_admin: '#7b61ff', ops: '#f59e0b', viewer: '#12b76a' }
const colorOf = (code: string) => ROLE_COLOR[code] || '#0ea5e9'

/** 权限模块：目录 → 页面（含隐藏详情页）→ 按钮；矩阵按「页面」分组 */
interface PermRow { kind: 'page' | 'button'; id: number; title: string; permission: string; attach: number[] }
interface Module { id: number; title: string; icon: string; rows: PermRow[] }
const modules = computed<Module[]>(() => {
  const out: Module[] = []
  const pushDir = (dir: any, pages: any[], fallbackTitle = '其他') => {
    const rows: PermRow[] = []
    for (const p of pages) {
      const hidden = pages.filter((x) => x.hidden && x.permission === p.permission && x.id !== p.id)
      rows.push({ kind: 'page', id: p.id, title: p.title, permission: p.permission, attach: [dir?.id, p.id, ...hidden.map((h) => h.id), ...(p.children || []).map((b: any) => b.id)].filter(Boolean) })
      for (const b of p.children || []) rows.push({ kind: 'button', id: b.id, title: b.title, permission: b.permission, attach: [dir?.id, p.id, ...hidden.map((h) => h.id), b.id].filter(Boolean) })
    }
    if (rows.length) out.push({ id: dir?.id || 0, title: dir?.title || fallbackTitle, icon: dir?.icon || 'link', rows })
  }
  for (const n of tree.value) {
    if (n.type === 'dir') pushDir(n, (n.children || []).filter((c: any) => !c.hidden))
    else if (n.type === 'menu' && !n.hidden) pushDir(null, [n], n.title)
  }
  return out
})
const roleOf = (id: number) => roles.value.find((r) => r.id === id)
const has = (role: any, row: PermRow) => role.menuIds.includes(row.id)

/** 单个权限矩阵（抽屉内）：勾选页面 = 同时勾选其隐藏详情页与所属目录 */
const drawer = reactive({ visible: false, role: null as any, draft: [] as number[] })
function openPerms(r: any) {
  Object.assign(drawer, { visible: true, role: r, draft: [...r.menuIds] })
}
function toggleDraft(row: PermRow) {
  const set = new Set(drawer.draft)
  if (set.has(row.id)) {
    if (row.kind === 'page') row.attach.forEach((i) => set.delete(i))
    else set.delete(row.id)
  } else row.attach.forEach((i) => set.add(i))
  drawer.draft = [...set]
}
async function saveDraft() {
  await systemApi.updateRole(drawer.role.id, { menuIds: drawer.draft })
  toast.success('角色权限已保存', `${drawer.role.name} · 变更已记录到操作日志`)
  drawer.visible = false
  await load()
}

/** 全量矩阵：直接切换某角色某权限项 */
async function toggleCell(role: any, row: PermRow) {
  if (role.code === 'super_admin' || saving.value) return
  const set = new Set(role.menuIds)
  if (set.has(row.id)) {
    if (row.kind === 'page') row.attach.forEach((i) => set.delete(i))
    else set.delete(row.id)
  } else row.attach.forEach((i) => set.add(i))
  saving.value = true
  try {
    await systemApi.updateRole(role.id, { menuIds: [...set] })
    toast.success('权限已更新', `${role.name} · ${row.title}`)
    await load()
  } finally {
    saving.value = false
  }
}

/* 新增 / 编辑 */
const dlg = reactive({ visible: false, id: 0, name: '', code: '', remark: '' })
function openCreate() {
  Object.assign(dlg, { visible: true, id: 0, name: '', code: '', remark: '' })
}
function openEdit(r: any) {
  Object.assign(dlg, { visible: true, id: r.id, name: r.name, code: r.code, remark: r.remark || '' })
}
async function saveRole() {
  if (!dlg.name.trim() || !dlg.code.trim()) return toast.warn('请填写角色名称与编码')
  const created = !dlg.id
  const data: any = created ? await systemApi.createRole({ name: dlg.name.trim(), code: dlg.code.trim(), remark: dlg.remark }) : await systemApi.updateRole(dlg.id, { name: dlg.name.trim(), remark: dlg.remark })
  dlg.visible = false
  toast.success(created ? '角色已创建' : '角色已更新', dlg.name)
  await load()
  if (created) openPerms(roleOf(data.id) || data)
}
async function removeRole(r: any) {
  const ok = await confirm({ title: '删除角色', danger: true, okText: '确认删除', icon: 'trash', text: `删除角色「${r.name}」？已分配用户的角色不可删除。` })
  if (!ok) return
  await systemApi.deleteRole(r.id)
  toast.success('角色已删除', r.name)
  await load()
}

async function load() {
  const [r, t]: any[] = await Promise.all([systemApi.roles(), systemApi.menus()])
  roles.value = r
  tree.value = t
}
const CODE_OK = computed(() => /^[a-z][a-z0-9_]{2,31}$/.test(dlg.code.trim()))
onMounted(load)
</script>

<template>
  <PageShell title="角色管理" desc="角色 → 权限（菜单 / API / 按钮共用同一权限串）；用户可拥有多个角色，权限取并集" layout="lay-auto-1fr">
    <template #actions>
      <button v-if="$can('system:role:create')" class="btn btn-primary" type="button" @click="openCreate"><CIcon name="plus" />新增角色</button>
    </template>

    <div class="scroll-area role-cards">
    <div class="grid row-cards-5">
      <div v-for="r in roles" :key="r.id" class="role-card" :style="{ '--rc': colorOf(r.code) + '33' }">
        <div class="role-top">
          <span class="role-ico" :style="{ background: `linear-gradient(135deg, ${colorOf(r.code)}, ${colorOf(r.code)}bb)` }"><CIcon :name="ROLE_ICON[r.code] || 'id-card'" /></span>
          <div style="min-width: 0">
            <div style="font-weight: 750; font-size: 15px; display: flex; gap: 8px; align-items: center">{{ r.name }}<span v-if="r.builtin" class="tag">内置</span></div>
            <div class="mono muted" style="font-size: 12px">{{ r.code }}</div>
          </div>
        </div>
        <div class="role-desc">{{ r.remark || '—' }}</div>
        <div class="role-stats"><div><b>{{ r.userCount }}</b><span>用户</span></div><div><b>{{ r.permCount }}</b><span>权限项</span></div></div>
        <div style="display: flex; gap: 6px">
          <button class="btn btn-sm btn-soft" type="button" @click="openPerms(r)"><CIcon name="sitemap" />配置权限</button>
          <button v-if="$can('system:role:update')" class="btn btn-sm" type="button" :disabled="r.code === 'super_admin'" @click="openEdit(r)"><CIcon name="edit" />编辑</button>
          <button v-if="!r.builtin && $can('system:role:delete')" class="btn btn-sm btn-ghost link-danger" style="margin-left: auto" type="button" title="删除" @click="removeRole(r)"><CIcon name="trash" /></button>
        </div>
      </div>
    </div>
    </div>

    <CardShell title="权限矩阵（全部角色）" icon="sitemap" sub="矩阵区内部滚动，表头吸顶；点击单元格即可切换授权" body-class="matrix-body">
      <template #extra>
        <span v-for="r in roles" :key="r.id" class="legend-item"><i :style="{ background: colorOf(r.code) }" />{{ r.name }}</span>
      </template>
      <div class="scroll-area">
        <table class="perm-matrix">
          <thead>
            <tr>
              <th>权限项</th>
              <th v-for="r in roles" :key="r.id" style="text-align: center; padding: 0 8px"><span style="display: inline-flex; align-items: center; gap: 5px; white-space: nowrap"><span class="dot" style="width: 7px; height: 7px; background: var(--t4)" :style="{ background: colorOf(r.code) }" />{{ r.name.slice(0, 4) }}</span></th>
            </tr>
          </thead>
          <tbody>
            <template v-for="m in modules" :key="m.id">
              <tr class="group">
                <td><span style="display: inline-flex; align-items: center; gap: 6px"><CIcon :name="m.icon" :size="14" />{{ m.title }}</span> <span class="muted" style="font-weight: 400; font-size: 12px">· {{ m.rows.filter((x) => x.kind === 'button').length + m.rows.filter((x) => x.kind === 'page').length }} 项</span></td>
                <td v-for="r in roles" :key="r.id"></td>
              </tr>
              <tr v-for="row in m.rows" :key="row.id">
                <td :style="{ paddingLeft: row.kind === 'button' ? '38px' : '18px' }">
                  <span v-if="row.kind === 'page'" style="font-weight: 650">{{ row.title }}</span>
                  <span class="mono" style="font-size: 12px; color: var(--t2); margin-left: 8px">{{ row.permission }}</span>
                </td>
                <td v-for="r in roles" :key="r.id">
                  <span class="cbx" :class="{ on: has(r, row) }" :style="r.code === 'super_admin' ? { opacity: .6, cursor: 'default' } : { cursor: 'pointer' }" @click="toggleCell(r, row)"><CIcon name="check" :size="11" /></span>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <div class="mt notice info" style="margin: 12px 18px"><CIcon name="info" /><div><b>权限标识规则</b><div>采用 <b>app:resource:action</b> 三段式，例如 <b>cert:certificate:issue</b>；菜单、API 与页面按钮共用同一权限串，前端按钮与后端接口同时校验。勾选页面会同时勾选其详情页与所属目录。</div></div></div>
    </CardShell>

    <Drawer v-model="drawer.visible" width="w-lg">
      <template #title><span class="tag" :style="{ background: colorOf(drawer.role?.code) + '22', color: colorOf(drawer.role?.code) }">{{ drawer.role?.code }}</span> {{ drawer.role?.name }} · 权限配置</template>
      <template #sub>{{ drawer.role?.remark }}</template>
      <div v-if="drawer.role?.code === 'super_admin'" class="notice info"><CIcon name="info" /><div><b>内置角色</b><div>超级管理员始终拥有全部权限，不可修改</div></div></div>
      <div v-else-if="drawer.role?.builtin" class="notice info"><CIcon name="info" /><div><b>内置角色</b><div>内置角色不可删除，但可以调整权限</div></div></div>
      <div class="scroll-area" style="max-height: calc(100vh - 220px); margin-top: 12px">
        <table class="perm-matrix">
          <thead><tr><th>模块 / 权限项</th><th style="width: 64px; text-align: center">允许</th></tr></thead>
          <tbody>
            <template v-for="m in modules" :key="m.id">
              <tr class="group"><td><CIcon :name="m.icon" :size="14" /> {{ m.title }} <span class="muted" style="font-weight: 400; font-size: 12px">· {{ m.rows.length }} 项</span></td><td></td></tr>
              <tr v-for="row in m.rows" :key="row.id">
                <td :style="{ paddingLeft: row.kind === 'button' ? '38px' : '18px' }">
                  <b v-if="row.kind === 'page'">{{ row.title }}</b>
                  <span class="mono" style="font-size: 12px; color: var(--t2)" :style="{ marginLeft: row.kind === 'page' ? '8px' : '0' }">{{ row.permission }}</span>
                  <span v-if="row.kind === 'button'" style="margin-left: 8px">{{ row.title }}</span>
                </td>
                <td><span class="cbx" :class="{ on: drawer.draft.includes(row.id) }" style="cursor: pointer" @click="toggleDraft(row)"><CIcon name="check" :size="11" /></span></td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <template #foot>
        <button class="btn" type="button" @click="drawer.visible = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="drawer.role?.code === 'super_admin'" @click="saveDraft"><CIcon name="check" />保存</button>
      </template>
    </Drawer>

    <Modal v-model="dlg.visible" :title="dlg.id ? '编辑角色' : '新增角色'" width="w-sm">
      <div class="form-grid" style="grid-template-columns: minmax(0, 1fr)">
        <div class="field"><label>角色名称<span class="req">*</span></label><input v-model="dlg.name" class="finput" placeholder="如 发布管理员" /></div>
        <div class="field"><label>角色编码<span class="req">*</span></label><input v-model="dlg.code" class="finput mono" :disabled="!!dlg.id" placeholder="如 release_admin（唯一）" /><div v-if="!dlg.id" class="hint">小写字母开头，可含数字与下划线</div></div>
        <div class="field"><label>描述</label><textarea v-model="dlg.remark" class="ftextarea" rows="2" placeholder="角色职责说明" /></div>
      </div>
      <template #foot>
        <button class="btn" type="button" @click="dlg.visible = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="!dlg.id && !CODE_OK" @click="saveRole">{{ dlg.id ? '保存' : '创建并配置权限' }}</button>
      </template>
    </Modal>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.link-danger { color: var(--red-text); }
/* 卡片体：矩阵区滚动 + 说明固定在底部；表头吸顶 */
:deep(.matrix-body) { display: grid; grid-template-rows: minmax(0, 1fr) auto; overflow: hidden; padding-top: 12px; }
.scroll-area :deep(thead th) { position: sticky; top: 0; z-index: 1; }
/* 角色卡片区：窄屏换行后最多占 44vh，其余空间留给权限矩阵；卡片区自身滚动 */
.role-cards { max-height: 44vh; overflow: auto; margin: -2px; padding: 2px; }
</style>
