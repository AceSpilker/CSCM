<script setup lang="ts">
/**
 * 原型线性图标（docs/frontend.html 视觉规范）：与 prototype/index.html 同源的 SVG 雪碧图（assets/icons.svg），
 * 统一 24 网格 / stroke 1.8。尺寸与颜色由所在容器决定（cscm-ui.css 的 .btn .ico / .mi .ico / .ticon .ico …），
 * 仅原型里用内联样式单独指定尺寸的位置才传 size。
 */
defineProps<{ name: string; size?: number | string }>()
</script>

<template>
  <svg class="ico" :style="size ? { width: typeof size === 'number' ? `${size}px` : size, height: typeof size === 'number' ? `${size}px` : size } : undefined" aria-hidden="true">
    <use :href="`#i-${name}`" />
  </svg>
</template>
