const defaults = [
  ['YouTube','https://www.youtube.com/','youtube'],
  ['GitHub','https://github.com/','github'],
  ['Gmail','https://mail.google.com/','gmail'],
  ['ChatGPT','https://chatgpt.com/','chatgpt'],
  ['Drive','https://drive.google.com/','drive']
]
function renderLinks(saved){
  const nav=document.querySelector('nav')
  nav.replaceChildren()
  for(const [name,url,icon] of [...defaults,...saved,['Add','https://add.ghazix.invalid/','plus']]){
    if(!/^https?:\/\//i.test(url)) continue
    const link=document.createElement('a'), tile=document.createElement('span'), label=document.createElement('b')
    link.href=url
    link.title=name
    tile.className='tile'
    if(icon){
      const img=new Image()
      img.alt=''
      img.src='../assets/icons/'+icon+(['plus','youtube','gmail','drive'].includes(icon)?'.svg':'.png')
      tile.append(img)
    }else tile.textContent=name.slice(0,1).toUpperCase()
    label.textContent=name
    link.append(tile,label)
    nav.append(link)
  }
}
renderLinks([])
