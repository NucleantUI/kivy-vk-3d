# allow kivy-vk to support 3D..

allow extra 3D based lib to work on top of kivy-vk / kivy-vk-skia

for now just allow it to load some objects, paint them with textures, and postion them in a 3D plane
and just some camera movement around.. 

later we can make a bigger deal of the whole 3D part

kivent dont have 3D physics soo hard to get movement and stuff like that.. 

i assume just project whole 3D engine to a texture, or something like it in kivent..
and kivy itself just supplies the menus and on screen display and general 2D..
and can also draw on Textures as we do now with Skia / PySpirv
and project that texture on the 3D models ..

# object loader

from what i could read then fastgltf + either cython or pybind would be nice place to start..

we already got ShaderInput 

soo dont know if we need a VertexInput which works the same way
by it dumps bytes into the container..
and in our case we just use this fastgltf wrap 
which just has PyBuffer support..

for now we should just be able to have some simple camera control
and ability to load and place models by loading them with the fastgltf / VertexInput

i assume that PySpirv should have enough functionality to atleast put textures on the object ?
either by models own Texture image, or by Skia  / PySpirv fragment shader.. (send texture to shader)

# use Skia / PySpirv as Object Textures..
now we should be able to take our already existing ability to draw on 2D planes and use that to draw textures for the 3D Objects.. 




# deps
kivy-vk / kivy-vk-skia is next to this working folder 
soo easy to target those.. else 
the zelda_vk also got a pip index you can temporary use for deps while working on it
as long you dont make it a permanent solution.. 