##########################################################################
#
#  Copyright (c) 2018, Alex Fuller. All rights reserved.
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

import pathlib
import re

import IECore
import IECoreScene

import Gaffer
import GafferCycles
import GafferUI


def _textureFiles( scene ) :

	def collect( network, attributes ) :

		if not isinstance( network, IECoreScene.ShaderNetwork ) :
			return

		key = network.hash()
		network.hashSubstitutions( attributes, key )
		if key in visited :
			return
		visited.add( key )
		network = network.copy()
		network.applySubstitutions( attributes )
		GafferCycles.IECoreCyclesPreview.ShaderNetworkAlgo.convertUSDShaders( network )

		for shader in network.shaders().values() :
			if shader.name not in ( "image_texture", "environment_texture" ) :
				continue
			parameters = shader.parameters
			name = parameters["filename"].value if "filename" in parameters else ""
			if name :
				textures.add( (
					name,
					# Cycles constructs image nodes in scene_linear. An explicit empty string requests auto detection.
					parameters["colorspace"].value if "colorspace" in parameters else "scene_linear",
					parameters["alpha_type"].value if "alpha_type" in parameters else "auto",
				) )

	textures = set()
	visited = set()
	globals = scene.globals()
	if "option:cycles:background:shader" in globals :
		collect( globals["option:cycles:background:shader"], IECore.CompoundObject() )

	paths = [ "/" ]
	while paths :
		IECore.Canceller.check( Gaffer.Context.current().canceller() )
		path = paths.pop()
		attributes = scene.fullAttributes( path, withGlobalAttributes = True )
		for key in attributes.keys() :
			if key.startswith( "cycles:" ) or key in ( "surface", "light", "displacement", "volume" ) :
				collect( attributes[key], attributes )
		for child in scene.childNames( path ) :
			paths.append( path.rstrip( "/" ) + "/" + str( child ) )

	files = set()
	for name, colorSpace, alphaType in textures :
		path = pathlib.Path( name )
		if "<UDIM>" in path.name :
			pattern = re.compile( re.escape( path.name ).replace( "<UDIM>", "([0-9]{4})" ) )
			tiles = []
			for tile in path.parent.iterdir() :
				match = pattern.fullmatch( tile.name )
				if match and int( match[1] ) >= 1001 and tile.is_file() :
					tiles.append( tile )
			if not tiles :
				raise RuntimeError( f"No UDIM tiles found for {name}" )
		else :
			tiles = [ path ]

		files.update( ( tile.as_posix(), colorSpace, alphaType ) for tile in tiles )

	return sorted( files )


def _update( scene, clear ) :

	globals = scene.globals()
	key = "option:cycles:scene:texture_cache_path"
	directory = globals[key].value if key in globals else ""
	files = _textureFiles( scene )
	sourceTextures = IECore.StringVectorData( sorted( { path for path, _, _ in files if path.lower().endswith( ".tx" ) } ) )
	changed = 0
	for path, colorSpace, alphaType in files :
		IECore.Canceller.check( Gaffer.Context.current().canceller() )
		changed += GafferCycles.IECoreCyclesPreview.updateTextureCache( path, directory, colorSpace, alphaType, clear, sourceTextures )

	return changed, len( files )


class _CacheButtons( GafferUI.Widget ) :

	def __init__( self, parent, **kw ) :

		self.__parent = parent
		self.__tracker = GafferUI.ContextTracker.acquireForFocus( parent )
		column = GafferUI.ListContainer( spacing = 4 )
		GafferUI.Widget.__init__( self, column, **kw )
		with column :
			with GafferUI.ListContainer( GafferUI.ListContainer.Orientation.Horizontal, spacing = 4 ) :
				self.__generate = GafferUI.Button( "Generate", toolTip = "Generate Cycles cache files for textures in this scene at the current frame." )
				self.__clear = GafferUI.Button( "Clear", toolTip = "Remove native Cycles cache files for textures in this scene at the current frame." )
			self.__status = GafferUI.Label()
		for button in ( self.__generate, self.__clear ) :
			button.clickedSignal().connect( Gaffer.WeakMethod( self.__clicked ) )

	def __clicked( self, button ) :

		clear = button is self.__clear
		window = self.ancestor( GafferUI.Window )
		if clear and not GafferUI.ConfirmationDialogue(
			"Clear Texture Cache", "Remove generated cache files used by this scene? Other scenes may share them.", confirmLabel = "Clear"
		).waitForConfirmation( parentWindow = window ) :
			return

		with self.__tracker.context( self.__parent ) :
			dialogue = GafferUI.BackgroundTaskDialogue( "Clearing texture cache" if clear else "Generating texture cache" )
			result = dialogue.waitForBackgroundTask( lambda : _update( self.__parent.node()["out"], clear ), parentWindow = window )
		if isinstance( result, tuple ) :
			count, total = result
			action = "Cleared" if clear else "Generated"
			self.__status.setText( f"{action} {count} cache files ({total} textures checked)." )
		else :
			self.__status.setText( "Cache operation interrupted." )
