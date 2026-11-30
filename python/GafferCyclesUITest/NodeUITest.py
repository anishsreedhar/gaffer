##########################################################################
#
#  Copyright (c) 2022, Cinesite VFX Ltd. All rights reserved.
#
#  Redistribution and use in source and binary forms, with or without
#  modification, are permitted provided that the following conditions are
#  met:
#
#      * Redistributions of source code must retain the above
#        copyright notice, this list of conditions and the following
#        disclaimer.
#
#      * Redistributions in binary form must reproduce the above
#        copyright notice, this list of conditions and the following
#        disclaimer in the documentation and/or other materials provided with
#        the distribution.
#
#      * Neither the name of John Haddon nor the names of
#        any other contributors to this software may be used to endorse or
#        promote products derived from this software without specific prior
#        written permission.
#
#  THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS
#  IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO,
#  THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR
#  PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR
#  CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL,
#  EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO,
#  PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
#  PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
#  LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
#  NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
#  SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
#
##########################################################################

import Gaffer
import GafferScene
import GafferUI
import GafferCycles
import GafferCyclesUI
import GafferUITest

class NodeUITest( GafferUITest.TestCase ) :

	def testTextureCacheActions( self ) :

		script = Gaffer.ScriptNode()
		script["options"] = GafferCycles.CyclesOptions()
		plug = script["options"]["options"]
		self.assertIn( "textureCacheActions", GafferUI.PlugLayout.layoutOrder( plug, includeCustomWidgets = True, section = "Texture Cache" ) )
		self.assertIsInstance( GafferUI.PlugLayout( plug ).customWidget( "textureCacheActions" ), GafferUI.Widget )

		script["plane"] = GafferScene.Plane()
		script["texture"] = GafferCycles.CyclesShader()
		script["texture"].loadShader( "image_texture" )
		script["surface"] = GafferCycles.CyclesShader()
		script["surface"].loadShader( "emission" )
		script["surface"]["parameters"]["color"].setInput( script["texture"]["out"]["color"] )
		script["assignment"] = GafferScene.ShaderAssignment()
		script["assignment"]["shader"].setInput( script["surface"]["out"]["emission"] )
		script["assignment"]["in"].setInput( script["plane"]["out"] )
		script["options"]["in"].setInput( script["assignment"]["out"] )

		directory = self.temporaryDirectory()
		for name in ( "albedo.1001.exr", "albedo.1002.exr", "albedo.1001.exr.0-123.tx", "albedo.0001.exr" ) :
			( directory / name ).touch()
		script["texture"]["parameters"]["filename"].setValue( ( directory / "albedo.<UDIM>.exr" ).as_posix() )
		script["texture"]["parameters"]["alpha_type"].setValue( "channel_packed" )
		self.assertEqual( GafferCyclesUI._TextureCache._textureFiles( script["options"]["out"] ), [
			( ( directory / f"albedo.{tile}.exr" ).as_posix(), "", "channel_packed" ) for tile in ( 1001, 1002 )
		] )

	def testLifetimes( self ) :

		self.assertNodeUIsHaveExpectedLifetime( GafferCycles )
