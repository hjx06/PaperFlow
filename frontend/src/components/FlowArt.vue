<template>
  <svg class="art" viewBox="0 0 520 420" fill="none" aria-hidden="true">
    <defs>
      <pattern id="dots" width="18" height="18" patternUnits="userSpaceOnUse">
        <circle cx="2" cy="2" r="1" fill="currentColor" opacity=".22" />
      </pattern>
      <linearGradient id="paper" x2=".9" y2="1">
        <stop stop-color="#fff" />
        <stop offset="1" stop-color="#e9ebff" />
      </linearGradient>
      <filter id="shadow" x="-50%" y="-50%" width="200%" height="220%">
        <feDropShadow dx="0" dy="12" stdDeviation="12" flood-color="#312e81" flood-opacity=".14" />
      </filter>
    </defs>
    <rect x="10" y="24" width="502" height="374" fill="url(#dots)" />
    <g stroke="#818cf8" stroke-width="1.4" stroke-dasharray="5 5">
      <path d="M52 122h102l59 59M302 115h92l54-54M284 276h143l42-42M53 345l47-47h128" />
    </g>
    <g filter="url(#shadow)" stroke-linejoin="round">
      <g transform="translate(121 67) rotate(13 145 145)">
        <rect width="259" height="290" rx="13" fill="#818cf8" stroke="#6366f1" />
        <rect x="-9" y="-6" width="259" height="287" rx="13" fill="#c7d2fe" stroke="#818cf8" />
      </g>
      <g transform="translate(126 48) rotate(-8 120 155)">
        <path
          d="M12 0H191L244 53V298Q244 310 232 310H12Q0 310 0 298V12Q0 0 12 0Z"
          fill="url(#paper)"
          stroke="#a5b4fc"
          stroke-width="1.6"
        />
        <path d="M191 0v41q0 12 12 12h41" fill="#c7d2fe" stroke="#a5b4fc" />
        <path d="M28 40h110M28 56h82" stroke="#3730a3" stroke-width="8" stroke-linecap="round" />
        <path d="M26 91h135M26 120h79" stroke="#c7d2fe" stroke-width="13" />
        <path
          d="M28 90h187M28 105h168M28 120h181M28 135h116M28 245h188M28 259h175M28 273h107"
          stroke="#8995bd"
          stroke-width="4"
          stroke-linecap="round"
        />
        <path d="M28 222v-62m0 62h185" stroke="#a5b4fc" stroke-width="2" />
        <path d="m32 211 45-27 42 15 44-23 42-13" stroke="#4f46e5" stroke-width="3.5" />
        <g
          v-for="[x, y] in [
            [32, 211],
            [77, 184],
            [119, 199],
            [163, 176],
            [205, 163],
          ]"
          :key="x"
        >
          <circle :cx="x" :cy="y" r="4" fill="white" stroke="#4f46e5" stroke-width="3" />
        </g>
      </g>
      <g transform="translate(61 153)">
        <rect width="84" height="66" rx="14" fill="#4f46e5" />
        <path d="M24 42V30q0-9 11-10M46 42V30q0-9 11-10" stroke="white" stroke-width="5" />
        <path d="M22 30h15v15H22zM44 30h15v15H44z" fill="white" />
      </g>
      <g transform="translate(337 223)">
        <rect width="113" height="87" rx="14" fill="white" stroke="#c7d2fe" />
        <path d="m25 46 35-23 29 37-64-14 26 21 9-44" stroke="#818cf8" stroke-width="2" />
        <g
          v-for="[x, y] in [
            [25, 46],
            [60, 23],
            [89, 60],
            [51, 67],
          ]"
          :key="x"
        >
          <circle :cx="x" :cy="y" r="6" fill="#4f46e5" />
        </g>
      </g>
    </g>
    <g
      v-for="[x, y] in [
        [52, 122],
        [448, 61],
        [469, 234],
        [53, 345],
      ]"
      :key="x"
    >
      <circle :cx="x" :cy="y" r="6" fill="var(--surface)" stroke="#818cf8" stroke-width="2" />
    </g>
  </svg>
</template>
