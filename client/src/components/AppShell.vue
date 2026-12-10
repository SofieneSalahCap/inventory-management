<template>
  <div class="app-shell" :class="{ collapsed, 'overlay-open': overlayOpen }">
    <!-- Dim layer behind the expanded sidebar overlay on phones -->
    <div class="scrim" @click="closeOverlay"></div>

    <aside class="sidebar" aria-label="Primary">
      <div class="sidebar-brand">
        <slot name="brand">
          <span class="brand-mark">{{ brandInitial }}</span>
          <span class="brand-text">
            <span class="brand-title">{{ brandTitle }}</span>
            <span v-if="brandSubtitle" class="brand-subtitle">{{ brandSubtitle }}</span>
          </span>
        </slot>
      </div>

      <nav class="sidebar-nav">
        <router-link
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="nav-item"
          :class="{ active: isActive(item.to) }"
          :title="item.label"
          :aria-label="item.label"
          :data-label="item.label"
          @click="closeOverlay"
        >
          <svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true">
            <!-- item.icon is an SVG path "d" string; without one, a plain dot is used -->
            <path v-if="item.icon" :d="item.icon" />
            <circle v-else cx="12" cy="12" r="3" />
          </svg>
          <span class="nav-label">{{ item.label }}</span>
        </router-link>
      </nav>

      <div class="sidebar-footer">
        <slot name="sidebar-footer"></slot>
        <button type="button" class="collapse-toggle" @click="toggleSidebar"
                :aria-expanded="String(expanded)"
                :aria-label="expanded ? 'Collapse sidebar' : 'Expand sidebar'">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path :d="!expanded ? 'M9 6l6 6-6 6' : 'M15 6l-6 6 6 6'" />
          </svg>
        </button>
      </div>
    </aside>

    <div class="shell-main">
      <header class="toolbar">
        <div class="toolbar-content">
          <!-- Existing global controls (filter bar, profile menu, language switcher) go here -->
          <slot name="toolbar"></slot>
        </div>
      </header>

      <main class="content">
        <div class="content-inner">
          <slot>
            <router-view />
          </slot>
        </div>
      </main>
    </div>
  </div>
</template>

<script>
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'

export default {
  name: 'AppShell',
  props: {
    // [{ to: '/orders', label: 'Orders', icon: 'M... (optional SVG path d)' }]
    navItems: { type: Array, required: true },
    brandTitle: { type: String, default: 'App' },
    brandSubtitle: { type: String, default: '' }
  },
  setup(props) {
    const route = useRoute()

    // Storage can throw (private mode, blocked cookies), so every access is guarded
    const STORAGE_KEY = 'sidebar-collapsed'
    const readStored = () => {
      try {
        const value = window.localStorage.getItem(STORAGE_KEY)
        return value === 'true' ? true : value === 'false' ? false : null
      } catch (err) {
        return null
      }
    }

    // Tablet and below start as a rail. Both queries are initialised synchronously in setup()
    // (not onMounted) so the first paint already has the right width and nothing jumps.
    const hasMatchMedia = typeof window !== 'undefined' && !!window.matchMedia
    const tabletQuery = hasMatchMedia ? window.matchMedia('(max-width: 1024px)') : null
    const phoneQuery = hasMatchMedia ? window.matchMedia('(max-width: 768px)') : null
    const isNarrow = ref(tabletQuery ? tabletQuery.matches : false)
    const isPhone = ref(phoneQuery ? phoneQuery.matches : false)
    const onTabletChange = (event) => { isNarrow.value = event.matches }
    const onPhoneChange = (event) => { isPhone.value = event.matches }
    if (tabletQuery) tabletQuery.addEventListener('change', onTabletChange)
    if (phoneQuery) phoneQuery.addEventListener('change', onPhoneChange)

    // null means "no explicit choice": follow the breakpoint. An explicit choice always wins,
    // but only above the phone breakpoint (see expanded).
    const storedChoice = ref(readStored())
    const desktopCollapsed = computed(() => (storedChoice.value !== null ? storedChoice.value : isNarrow.value))

    // Phone only: the rail is always visible and this flags the temporary full-width overlay.
    // Session-only on purpose, so it never touches localStorage and never reopens on reload.
    const overlayOpen = ref(false)
    const closeOverlay = () => { overlayOpen.value = false }

    // On phones the stored desktop choice is ignored: the rail is the resting state and only
    // the overlay expands it. Elsewhere the sidebar is expanded unless collapsed.
    const expanded = computed(() => (isPhone.value ? overlayOpen.value : !desktopCollapsed.value))
    // Drives the icons-only rail rules; the overlay must show labels, so it is not "collapsed"
    const collapsed = computed(() => !expanded.value)

    const toggleSidebar = () => {
      if (isPhone.value) {
        overlayOpen.value = !overlayOpen.value
        return
      }
      // Flip what the user currently sees, which may be the automatic default
      const next = !desktopCollapsed.value
      storedChoice.value = next
      try {
        window.localStorage.setItem(STORAGE_KEY, String(next))
      } catch (err) {
        // Choice still applies for this session, it just will not persist
      }
    }

    // Listen for Escape only while the overlay is open so there is no global handler otherwise
    const onKeydown = (event) => { if (event.key === 'Escape') closeOverlay() }
    watch(overlayOpen, (open) => {
      if (open) document.addEventListener('keydown', onKeydown)
      else document.removeEventListener('keydown', onKeydown)
    })
    // Growing past the phone breakpoint with the overlay open would leave a stale scrim
    watch(isPhone, (phone) => { if (!phone) closeOverlay() })

    onBeforeUnmount(() => {
      if (tabletQuery) tabletQuery.removeEventListener('change', onTabletChange)
      if (phoneQuery) phoneQuery.removeEventListener('change', onPhoneChange)
      document.removeEventListener('keydown', onKeydown)
    })

    const brandInitial = computed(() => (props.brandTitle || 'A').charAt(0).toUpperCase())

    // '/' must only match exactly, otherwise Overview would be active on every page
    const isActive = (to) => (to === '/' ? route.path === '/' : route.path === to || route.path.startsWith(to + '/'))

    return { collapsed, expanded, overlayOpen, closeOverlay, brandInitial, isActive, toggleSidebar }
  }
}
</script>

<style scoped>
.app-shell {
  display: grid;
  grid-template-columns: var(--sidebar-width) 1fr;
  min-height: 100vh;
  transition: grid-template-columns var(--transition);
}
.app-shell.collapsed {
  grid-template-columns: var(--sidebar-width-collapsed) 1fr;
}

.sidebar {
  position: sticky;
  top: 0;
  height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--color-sidebar-bg);
  color: var(--color-sidebar-text);
  border-right: 1px solid var(--color-sidebar-border);
  overflow: hidden;
  /* Above the sticky toolbar so rail tooltips are never covered */
  z-index: 15;
}

.sidebar-brand {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  height: var(--toolbar-height);
  flex: none;
  padding: 0 var(--space-4);
  border-bottom: 1px solid var(--color-sidebar-border);
  color: var(--color-sidebar-text-active);
}
.brand-mark {
  flex: none;
  display: grid;
  place-items: center;
  width: var(--space-6);
  height: var(--space-6);
  border-radius: var(--radius-md);
  background: var(--color-accent);
  font-weight: var(--weight-semibold);
}
.brand-text { display: flex; flex-direction: column; min-width: 0; }
.brand-title { font-weight: var(--weight-semibold); font-size: var(--text-base); line-height: var(--leading-tight); }
.brand-subtitle { font-size: var(--text-xs); color: var(--color-sidebar-text); }

.sidebar-nav {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  padding: var(--space-4) var(--space-3);
  overflow-y: auto;
}
.nav-item {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
  color: var(--color-sidebar-text);
  text-decoration: none;
  font-size: var(--text-sm);
  font-weight: var(--weight-medium);
  transition: background var(--transition), color var(--transition);
}
.nav-item:hover { background: var(--color-sidebar-hover); color: var(--color-sidebar-text-active); }
.nav-item:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.nav-item.active { background: var(--color-sidebar-active); color: var(--color-sidebar-text-active); }
.nav-icon { flex: none; width: var(--space-5); height: var(--space-5); fill: none; stroke: currentColor; stroke-width: 1.75; stroke-linecap: round; stroke-linejoin: round; }
.nav-label { white-space: nowrap; }

.sidebar-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  padding: var(--space-3) var(--space-4);
  border-top: 1px solid var(--color-sidebar-border);
}
.collapse-toggle {
  display: grid;
  place-items: center;
  width: var(--space-6);
  height: var(--space-6);
  padding: 0;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: inherit;
  cursor: pointer;
}
.collapse-toggle:hover { background: var(--color-sidebar-hover); }
.collapse-toggle svg { width: var(--space-5); height: var(--space-5); fill: none; stroke: currentColor; stroke-width: 1.75; stroke-linecap: round; stroke-linejoin: round; }

/* Collapsed rail: icons only */
.collapsed .brand-text,
.collapsed .nav-label { display: none; }
.collapsed .nav-item { justify-content: center; }
.collapsed .nav-item.active { box-shadow: inset 0 0 0 1px var(--color-accent); }
.collapsed .sidebar-footer { justify-content: center; }
/* Brand shows only the centred mark in the rail; same height as the toolbar so borders align */
.collapsed .sidebar-brand { justify-content: center; padding: 0; }

/* Rail tooltip. position: fixed escapes the overflow clipping of .sidebar and .sidebar-nav
   (needed for vertical scroll) without JS. With top/bottom left auto, the box keeps its
   static position, which for a flex child is vertically centred on the icon. */
.collapsed .nav-item::after {
  content: attr(data-label);
  position: fixed;
  left: calc(var(--sidebar-width-collapsed) + var(--space-2));
  z-index: 40;
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  background: var(--color-sidebar-bg);
  color: var(--color-sidebar-text-active);
  box-shadow: var(--shadow-md);
  font-size: var(--text-xs);
  white-space: nowrap;
  pointer-events: none;
  opacity: 0;
  visibility: hidden;
  transition: opacity var(--transition), visibility var(--transition);
}
.collapsed .nav-item:focus-visible::after { opacity: 1; visibility: visible; }
/* Hover only where it is a real pointer state; on touch it sticks after a tap */
@media (hover: hover) {
  .collapsed .nav-item:hover::after { opacity: 1; visibility: visible; }
}

.shell-main { display: flex; flex-direction: column; min-width: 0; }
.toolbar {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: var(--toolbar-height);
  padding: var(--space-2) var(--space-5);
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border);
}
.toolbar-content { flex: 1; min-width: 0; }

.content { flex: 1; padding: var(--space-5); }
.content-inner { max-width: var(--content-max-width); margin: 0 auto; }

.scrim { display: none; }

/* Phones: the rail stays in flow; the toggle expands the sidebar as an overlay above the content */
@media (max-width: 768px) {
  /* Fixed to the rail width whatever the state, so opening the overlay never reflows the page */
  .app-shell, .app-shell.collapsed { grid-template-columns: var(--sidebar-width-collapsed) 1fr; }
  /* The overlay sidebar is out of flow, so pin the main column or it would slide into the rail slot */
  .shell-main { grid-column: 2; }
  .scrim { position: fixed; inset: 0; z-index: 20; background: var(--color-scrim); }
  .overlay-open .scrim { display: block; }
  .overlay-open .sidebar {
    position: fixed;
    inset: 0 auto 0 0;
    height: auto;
    width: var(--sidebar-width);
    /* Above the scrim and the sticky toolbar */
    z-index: 30;
    box-shadow: var(--shadow-md);
  }
  .content { padding: var(--space-4); }
}
</style>
