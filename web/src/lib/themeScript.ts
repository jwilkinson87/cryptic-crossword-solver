/**
 * A tiny script that runs before the first paint so the page never flashes
 * the wrong theme. It is deliberately inline and synchronous: it has to
 * execute before the body renders.
 */
export const themeScript = `(function(){try{var s=localStorage.getItem("ccx-theme");var t=s==="light"||s==="dark"?s:(window.matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light");var r=document.documentElement;r.classList.toggle("dark",t==="dark");r.classList.toggle("light",t==="light");r.style.colorScheme=t;}catch(e){}})();`;
