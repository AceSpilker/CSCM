<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import ListState from '@/components/ListState.vue'
import { useRouter } from 'vue-router'
import PageShell from '@/components/PageShell.vue'
import Modal from '@/components/ui/Modal.vue'
import Tabs, { type TabItem } from '@/components/Tabs.vue'
import { toast, confirm } from '@/components/ui/feedback'
import { M } from '@/components/ui/status'
import { systemApi } from '@/api/auth'

const router = useRouter()
const list = ref<any[]>([])
const loading = ref(false)
/** 当前是否带有筛选条件（用于区分「筛选无结果」与「没有数据」，docs/frontend.html 空状态） */
const isFiltered = computed(() => !!(query.role || query.search || tab.value !== 'ALL'))
function clearFilter() {
  query.search = ''
  query.role = ''
  tab.value = 'ALL'
  query.page = 1
  load()
}
const total = ref(0)
const roles = ref<any[]>([])
const counts = reactive<Record<string, number>>({ ALL: 0, ENABLED: 0, DISABLED: 0 })
const tab = ref('ALL')
const query = reactive({ page: 1, page_size: 20, search: '', role: '' })

const tabItems = computed<TabItem[]>(() => ([
  { key: 'ALL', label: '全部' }, { key: 'ENABLED', label: '启用' }, { key: 'DISABLED', label: '已禁用' },
] as TabItem[]).map((t) => ({ ...t, count: counts[t.key] ?? 0 })))

async function load() {
  loading.value = true
  try {
    const data: any = await systemApi.users({ ...query, search: query.search || undefined, role: query.role || undefined, tab: tab.value })
    list.value = data.list
    total.value = data.total
    Object.assign(counts, data.counts || {})
    if (data.roles?.length) roles.value = data.roles
  } finally {
    loading.value = false
  }
}
let timer: number | null = null
watch(() => query.search, () => {
  if (timer) clearTimeout(timer)
  timer = window.setTimeout(() => ((query.page = 1), load()), 180)
})

/* 角色标签配色（原型：超级管理员 rose / 普通查看 green / 其余 blue） */
const roleCls = (code: string) => (code === 'super_admin' ? 'tag-rose' : code === 'viewer' ? 'tag-green' : 'tag-blue')
const roleTag = (name: string) => roles.value.find((r) => r.name === name) || { name, code: '' }

/* 新增 / 编辑 */
const pwdVisible = ref(false)
const dlg = reactive({ visible: false, saving: false, id: 0, username: '', nickname: '', email: '', phone: '', password: '', roleIds: [] as number[], status: true })
const editing = computed(() => dlg.id > 0)
function randomPwd() {
  const pool = 'abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789!@#$%&*'
  const pick = (s: string) => s[Math.floor(Math.random() * s.length)]
  let pwd = [pick('ABCDEFGHJKLMNPQRSTUVWXYZ'), pick('abcdefghijkmnpqrstuvwxyz'), pick('23456789'), pick('!@#$%&*')]
  while (pwd.length < 14) pwd.push(pick(pool))
  return pwd.sort(() => Math.random() - 0.5).join('')
}
function openCreate() {
  Object.assign(dlg, { visible: true, id: 0, username: '', nickname: '', email: '', phone: '', password: randomPwd(), roleIds: [], status: true })
  pwdVisible.value = false
}
function openEdit(row: any) {
  Object.assign(dlg, { visible: true, id: row.id, username: row.username, nickname: row.nickname || '', email: row.email || '', phone: row.phone || '',
    password: '', roleIds: [...(row.roleIds || [])], status: row.status })
  pwdVisible.value = false
}
const PWD_OK = computed(() => editing.value || !dlg.password || dlg.password.length >= 10)
async function save() {
  if (!dlg.username.trim()) return toast.warn('请输入用户名')
  if (!dlg.nickname.trim()) return toast.warn('请输入姓名')
  if (!dlg.roleIds.length) return toast.warn('请至少分配一个角色')
  if (!PWD_OK.value) return toast.warn('初始密码至少 10 位')
  dlg.saving = true
  try {
    if (editing.value) {
      await systemApi.updateUser(dlg.id, { nickname: dlg.nickname, email: dlg.email, phone: dlg.phone, roles: dlg.roleIds, status: dlg.status, ...(dlg.password ? { password: dlg.password } : {}) })
      toast.success('用户已更新', `${dlg.nickname} · ${dlg.username}`)
    } else {
      await systemApi.createUser({ username: dlg.username, nickname: dlg.nickname, email: dlg.email, phone: dlg.phone, password: dlg.password || undefined, roles: dlg.roleIds })
      toast.success('用户已创建', '密码已使用哈希算法存储')
    }
    dlg.visible = false
    await load()
  } finally {
    dlg.saving = false
  }
}

/* 重置密码 */
const reset = reactive({ visible: false, row: null as any, password: '' })
function openReset(row: any) {
  Object.assign(reset, { visible: true, row, password: randomPwd() })
}
async function doReset() {
  if (reset.password.length < 8) return toast.warn('新密码至少 8 位')
  await systemApi.resetPassword(reset.row.id, { password: reset.password })
  reset.visible = false
  toast.success('密码已重置', `${reset.row.nickname || reset.row.username} 的登录会话已失效`)
}

/* 更多操作 */
const more = reactive({ visible: false, row: null as any })
async function toggleUser(row: any) {
  await systemApi.updateUser(row.id, { status: !row.status, roles: row.roleIds || [] })
  toast.success(row.status ? '用户已禁用' : '用户已启用', row.nickname || row.username)
  more.visible = false
  await load()
}
async function removeUser(row: any) {
  more.visible = false
  const ok = await confirm({ title: '删除用户', danger: true, okText: '确认删除', icon: 'trash', html: `将软删除用户 <b>${row.nickname || row.username}</b>（${row.username}），其操作日志予以保留。` })
  if (!ok) return
  await systemApi.deleteUser(row.id)
  toast.success('用户已删除', row.nickname || row.username)
  await load()
}
const roleOptions = computed(() => roles.value.map((r) => ({ value: String(r.id), label: r.name })))

onMounted(load)
</script>

<template>
  <PageShell title="用户管理" desc="多用户登录与权限管理；登录连续失败 5 次锁定 15 分钟，支持记录登录 IP">
    <template #actions>
      <button class="btn" type="button" @click="router.push('/log/login')"><CIcon name="history" />登录记录</button>
      <button v-if="$can('system:user:create')" class="btn btn-primary" type="button" @click="openCreate"><CIcon name="plus" />新增用户</button>
    </template>
    <section class="card list-card">
      <Tabs :items="tabItems" :active="tab" @change="((tab = $event), (query.page = 1), load())" />
      <div class="toolbar bordered">
        <div class="input w-sm">
          <CIcon name="search" />
          <input v-model="query.search" placeholder="搜索姓名、用户名、邮箱" @keyup.esc="((query.search = ''), load())" />
        </div>
        <select v-model="query.role" class="fselect" style="width: 150px" @change="((query.page = 1), load())">
          <option value="">全部角色</option>
          <option v-for="r in roleOptions" :key="r.value" :value="r.value">{{ r.label }}</option>
        </select>
      </div>
      <div class="list-scroll">
        <div v-if="list.length && !loading" class="tbl-wrap">
          <table class="tbl">
            <thead>
              <tr><th>用户</th><th>角色</th><th class="col-md">邮箱</th><th>状态</th><th>最后登录</th><th class="col-lg">创建时间</th><th class="r"></th></tr>
            </thead>
            <tbody>
              <tr v-for="u in list" :key="u.id" class="clickable" @click="openEdit(u)">
                <td>
                  <div class="ncell">
                    <span class="avatar sm" style="background: linear-gradient(135deg, #3d63f5, #7b61ff); margin-right: 0">{{ (u.nickname || u.username || '?').charAt(0).toUpperCase() }}</span>
                    <div style="min-width: 0"><b>{{ u.nickname || u.username }}</b><span class="sub mono">@{{ u.username }}</span></div>
                  </div>
                </td>
                <td><div class="chips" style="flex-wrap: nowrap"><span v-for="n in u.roles" :key="n" class="tag" :class="roleCls(roleTag(n).code)">{{ n }}</span></div></td>
                <td class="col-md"><span class="mono" style="font-size: 12.5px; color: var(--t2)">{{ u.email || '—' }}</span></td>
                <td><Pill :map="M.USER" :k="u.status ? 'ENABLED' : 'DISABLED'" /></td>
                <td><span class="mono" style="font-size: 12px">{{ (u.lastLogin || '—').slice(0, 16) }}</span><div class="sub mono">{{ u.lastLoginIp || '—' }}</div></td>
                <td class="col-lg"><span class="mono" style="font-size: 12px; color: var(--t2)">{{ (u.createTime || '').slice(0, 10) }}</span></td>
                <td class="r" @click.stop>
                  <div class="actions">
                    <button v-if="$can('system:user:update')" class="btn btn-soft btn-xs" type="button" @click="openEdit(u)"><CIcon name="edit" />编辑</button>
                    <button v-if="$can('system:user:resetPwd')" class="btn btn-ghost btn-xs" type="button" title="重置密码" @click="openReset(u)"><CIcon name="key" /></button>
                    <button class="btn btn-ghost btn-xs" type="button" title="更多" @click="((more.row = u), (more.visible = true))"><CIcon name="more" /></button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <ListState
          v-else
          :loading="loading"
          :filtered="isFiltered"
          icon="users"
          title="暂无用户"
          desc=""
      action-text="新增用户"
      @action="openCreate"
      :can-action="$can('system:user:create')"
          @clear="clearFilter"
        />
      </div>
      <Pager v-if="total" :total="total" :page="query.page" :page-size="query.page_size" @update:page="((query.page = $event), load())" />
    </section>

    <Modal v-model="dlg.visible" :title="editing ? '编辑用户' : '新增用户'" width="w-lg" sub="密码使用哈希算法存储，不支持找回明文">
      <div class="form-grid">
        <div class="field"><label>用户名<span class="req">*</span></label><input v-model="dlg.username" class="finput" :disabled="editing" placeholder="登录账号" /></div>
        <div class="field"><label>姓名<span class="req">*</span></label><input v-model="dlg.nickname" class="finput" placeholder="真实姓名" /></div>
        <div class="field"><label>邮箱</label><input v-model="dlg.email" class="finput" type="email" placeholder="用于接收通知" /></div>
        <div class="field"><label>手机</label><input v-model="dlg.phone" class="finput" placeholder="可选" /></div>
        <div class="field full"><label>角色<span class="req">*</span></label>
          <div class="chips">
            <span v-for="r in roles" :key="r.id" class="chip" :class="{ active: dlg.roleIds.includes(r.id) }" @click="dlg.roleIds.includes(r.id) ? (dlg.roleIds = dlg.roleIds.filter((x) => x !== r.id)) : dlg.roleIds.push(r.id)">{{ r.name }}</span>
          </div>
          <div class="hint">可分配多个角色，权限取并集；超级管理员拥有全部权限</div>
        </div>
        <div class="field full"><label>{{ editing ? '重置密码' : '初始密码' }}</label>
          <div class="input-group">
            <input v-model="dlg.password" class="finput mono" :type="pwdVisible ? 'text' : 'password'" :placeholder="editing ? '留空表示不修改密码' : '至少 10 位'" />
            <span class="suffix"><span class="link" @click="pwdVisible = !pwdVisible">{{ pwdVisible ? '隐藏' : '显示' }}</span><span style="margin: 0 6px; color: var(--border-2)">|</span><span class="link" @click="dlg.password = randomPwd()">随机生成</span></span>
          </div>
          <div class="hint">{{ editing ? '留空表示不修改密码' : '至少 10 位，包含大小写字母、数字与符号' }}</div>
        </div>
        <div v-if="editing" class="field full"><label>状态</label>
          <div class="radio-cards">
            <div class="rc" :class="{ active: dlg.status }" @click="dlg.status = true"><b>启用</b><span>可正常登录</span></div>
            <div class="rc" :class="{ active: !dlg.status }" @click="dlg.status = false"><b>禁用</b><span>禁止登录，保留记录</span></div>
          </div>
        </div>
      </div>
      <template #foot>
        <button class="btn" type="button" @click="dlg.visible = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="dlg.saving" @click="save"><CIcon name="check" />保存</button>
      </template>
    </Modal>

    <Modal v-model="reset.visible" title="重置密码" width="w-sm" :sub="reset.row ? `${reset.row.nickname || reset.row.username} · ${reset.row.username}` : ''">
      <div class="notice warn"><CIcon name="alert-triangle" /><div><b>敏感操作</b><div>重置后原密码立即失效，该用户的登录会话将被强制退出。此操作会记录到操作日志。</div></div></div>
      <div class="mt field"><label>新密码</label>
        <div class="input-group">
          <input v-model="reset.password" class="finput mono" type="text" />
          <span class="suffix"><span class="link" @click="reset.password = randomPwd()">随机生成</span></span>
        </div>
      </div>
      <template #foot>
        <button class="btn" type="button" @click="reset.visible = false">取消</button>
        <button class="btn btn-primary" type="button" @click="doReset"><CIcon name="check" />确认重置</button>
      </template>
    </Modal>

    <Modal v-model="more.visible" title="用户操作" width="w-sm" :sub="more.row?.nickname || more.row?.username">
      <div style="display: flex; flex-direction: column; gap: 8px">
        <a class="btn" style="justify-content: flex-start" @click="((more.visible = false), router.push({ path: '/log/operations', query: { user: more.row.username } }))"><CIcon name="file-text" />查看操作记录</a>
        <a class="btn" style="justify-content: flex-start" @click="((more.visible = false), router.push({ path: '/log/login', query: { username: more.row.username } }))"><CIcon name="history" />查看登录记录</a>
        <button v-if="!more.row?.superuser" class="btn" style="justify-content: flex-start" type="button" @click="toggleUser(more.row)"><CIcon :name="more.row?.status ? 'pause' : 'play'" />{{ more.row?.status ? '禁用用户' : '启用用户' }}</button>
        <button v-if="!more.row?.superuser" class="btn btn-danger" style="justify-content: flex-start" type="button" @click="removeUser(more.row)"><CIcon name="trash" />删除用户</button>
      </div>
      <template #foot><button class="btn" type="button" @click="more.visible = false">关闭</button></template>
    </Modal>
  </PageShell>
</template>

<style scoped>
.mono, :deep(.mono) { font-family: var(--mono); }
.sub { font-size: 11.5px; color: var(--t3); margin-top: 1px; display: block; }
</style>
