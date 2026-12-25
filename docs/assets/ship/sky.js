// Space behind the ship: flat colour, few stars, one planet at the lower left. Drawn per pixel, so it moves while the ship stands still.
export const SKY_GLSL = `
uniform float time,way,close; uniform vec2 extent,centre,heading; uniform vec3 uBg,uPlanet,uPlanet2,uRim,uStars;
float dice(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
float stars(vec2 p,float cell,float density,float drift){
  vec2 q=vec2(dot(p,heading)+way*drift,dot(p,vec2(-heading.y,heading.x))); float s=0.; vec2 c=floor(q/cell);
  for(int i=-1;i<=1;i++){ vec2 k=c+vec2(float(i),0.); float w=dice(k+cell); if(w>density) continue; vec2 o=vec2(dice(k+3.1),.15+.7*dice(k+7.7)); vec2 d=q-(k+o)*cell; float r=.55+1.05*dice(k+1.3); float f=.72+.28*sin(time*(.6+w*3.)+w*90.); s+=smoothstep(r+.7,r-.5,length(d))*f*(.4+.6*dice(k+5.)); }
  return s; }
vec3 space(vec2 v){
  vec2 p=(v-.5)*extent, m=centre; vec3 c=uBg;
  float s=stars((p+m*.35)/close,64.,.34,.35)*.55+stars((p+m*.7)/close,118.,.42,.7)*.8+stars((p+m)/close,230.,.4,1.)*1.15; c=mix(c,uStars,clamp(s,0.,1.)*.9);
  float g=min(extent.x*.62,extent.y*1.05), R=g*.98; vec2 q=p-(vec2(-extent.x*.40,-extent.y*.5-g*.66)-m*.5); float l=length(q);
  float rim=smoothstep(R+1.,R-1.,l); float band=q.y*.985-q.x*.17+sin(q.x/g*3.1+1.)*g*.018; float b1=smoothstep(-1.,1.,sin(band/g*17.)+.35); vec3 pl=mix(uPlanet,uPlanet2,b1*.75);
  pl=mix(pl,uRim,smoothstep(R*.93,R,l)*.55); pl*=mix(.72,1.,smoothstep(-.9,.55,dot(q/R,vec2(.6,.8))));
  c+=uRim*exp(-max(0.,l-R)/(g*.035))*.28*(1.-rim); return mix(c,pl,rim); }
`;
