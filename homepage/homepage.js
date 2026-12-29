function clock(){
  const now = new Date()
  document.querySelector('#date').textContent = now.toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric',year:'numeric'})
  document.querySelector('time').textContent = now.toLocaleTimeString('en-US',{hour:'numeric',minute:'2-digit'})
}
let clockTimer
function scheduleClock(){
  clearTimeout(clockTimer)
  if(document.hidden || minimized)return
  clock()
  clockTimer = setTimeout(scheduleClock,60000-Date.now()%60000)
}
let minimized = false
scheduleClock()

const ghostButton = document.querySelector('#ghost')
ghostButton.onclick = () => {
  const link = document.createElement('a')
  link.href = 'https://ghost.ghazix.invalid/'
  link.click()
}
window.addEventListener('load', () => {
  new ResizeObserver(measure).observe(wordmark)
  const originalBird = bird, originalFlock = flock, originalDot = dot, originalGlow = glow
  const systemMotion = matchMedia('(prefers-reduced-motion: reduce)')
  let active = false
  const skip = () => {}
  // Replace the reference visibility handler so tab changes cannot restart a disabled loop.
  document.removeEventListener('visibilitychange',visibility)
  function resume(){
    cancelAnimationFrame(frameId)
    frameId = 0
    previous = null
    scheduleClock()
    if(active && !systemMotion.matches && !document.hidden && !minimized)
      frameId = requestAnimationFrame(loop)
    else c.clearRect(0,0,innerWidth,innerHeight)
  }
  document.addEventListener('visibilitychange',resume)
  systemMotion.addEventListener('change',resume)
  resume()
  const wallpaper = new Image()
  wallpaper.id='wallpaper'

  window.homeVisibility = value => {
    minimized = value
    resume()
  }
  window.applyPreferences = options => {
    minimized = options.minimized
    document.forms[0].action = options.engine
    document.querySelector('input').ariaLabel = 'Search the web'
    ghostButton.classList.toggle('active',options.private)
    if(options.private) ghostButton.title='Open another isolated Ghost window'
    document.body.classList.toggle('quiet',!options.effects || options.reduced)
    document.body.classList.toggle('custom',!!options.image)
    if(options.image){wallpaper.src=options.image;document.body.prepend(wallpaper)}
    else wallpaper.remove()
    bird = options.falcon ? originalBird : skip
    flock = options.birds ? originalFlock : skip
    // The reference uses small dots and five-pixel halos for the particle layer.
    dot = options.particles ? originalDot : (x,y,r,f)=>{if(r>5)originalDot(x,y,r,f)}
    glow = !options.effects ? skip : options.particles ? originalGlow :
      (x,y,r,col)=>{if(r>5)originalGlow(x,y,r,col)}
    active = options.animations && !options.reduced &&
      (options.falcon || options.birds || options.particles || options.effects)
    measure()
    resume()
  }
})
