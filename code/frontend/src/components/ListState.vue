<script setup lang="ts">
/** 列表加载 / 空状态（docs/frontend.html 交互规则 · docs/modules.html 状态完备）：
 *  loading → 骨架屏；有筛选条件但无结果 → "筛选无结果 + 清除筛选"；确实无数据 → 引导按钮（如申请第一张证书）。 */
withDefaults(defineProps<{
  loading?: boolean
  filtered?: boolean
  icon?: string
  title?: string
  desc?: string
  actionText?: string
  rows?: number
  canAction?: boolean
}>(), { loading: false, filtered: false, icon: 'inbox', title: '暂无数据', desc: '', actionText: '', rows: 6, canAction: true })
defineEmits<{ (e: 'clear'): void; (e: 'action'): void }>()
const WIDTHS = ['18%', '32%', '24%', '46%', '28%', '38%', '22%', '42%']
</script>

<template>
  <div v-if="loading" class="skel" aria-busy="true">
    <div v-for="i in rows" :key="i" class="skel-row">
      <span class="skel-cell skel-ico" />
      <span v-for="j in 5" :key="j" class="skel-cell" :style="{ width: WIDTHS[(i + j) % WIDTHS.length] }" />
      <span class="skel-cell skel-btn" />
    </div>
  </div>
  <div v-else class="tbl-empty">
    <CIcon :name="filtered ? 'search' : icon" />
    <template v-if="filtered">
      <div class="se-title">没有匹配的结果</div>
      <div class="se-desc">尝试调整关键字或清除筛选条件</div>
      <button class="btn" type="button" @click="$emit('clear')"><CIcon name="x" />清除筛选</button>
    </template>
    <template v-else>
      <div class="se-title">{{ title }}</div>
      <div v-if="desc" class="se-desc">{{ desc }}</div>
      <button v-if="actionText && canAction" class="btn btn-primary" type="button" @click="$emit('action')"><CIcon name="plus" />{{ actionText }}</button>
    </template>
  </div>
</template>
