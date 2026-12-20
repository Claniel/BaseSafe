package dev.basesafe.gametest;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.renderer.block.model.BakedQuad;
import net.minecraft.client.resources.model.BakedModel;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.util.RandomSource;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;

import net.fabricmc.fabric.api.client.gametest.v1.context.TestServerConnection;
import net.fabricmc.fabric.api.client.gametest.v1.context.TestSingleplayerContext;

/** The few calls that are different in Minecraft 1.21.4. */
final class GameImpl {
	static final String VERSION = "1.21.4";

	static Block block(String name) {
		return BuiltInRegistries.BLOCK.getValue(ResourceLocation.withDefaultNamespace(name));
	}

	static String name(Block block) {
		return BuiltInRegistries.BLOCK.getKey(block).toString();
	}

	static Screen screen(Minecraft mc) {
		return mc.screen;
	}

	static boolean loading(Minecraft mc) {
		return mc.getOverlay() != null;
	}

	static boolean missing(Minecraft mc, BlockState state) {
		var models = mc.getModelManager();
		return models.getBlockModelShaper().getBlockModel(state) == models.getMissingModel();
	}

	/** How many different sets of quads the game draws for this state over the given positions. */
	static int distinctModels(Minecraft mc, BlockState state, List<BlockPos> positions) {
		BakedModel model = mc.getModelManager().getBlockModelShaper().getBlockModel(state);
		Set<List<Integer>> seen = new HashSet<>();
		RandomSource random = RandomSource.create();
		for (BlockPos pos : positions) {
			List<Integer> quads = new ArrayList<>();
			for (Direction side : sidesAndNull()) {
				random.setSeed(state.getSeed(pos)); // exactly what the block renderer does
				for (BakedQuad quad : model.getQuads(state, side, random)) {
					quads.add(Arrays.hashCode(quad.getVertices()));
				}
			}
			seen.add(quads);
		}
		return seen.size();
	}

	private static List<Direction> sidesAndNull() {
		List<Direction> out = new ArrayList<>(Arrays.asList(Direction.values()));
		out.add(null);
		return out;
	}

	static void waitForChunks(TestSingleplayerContext world) {
		world.getClientWorld().waitForChunksRender();
	}

	static void waitForChunks(TestServerConnection connection) {
		connection.getClientWorld().waitForChunksRender();
	}

	private GameImpl() {
	}
}
